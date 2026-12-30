#!/usr/bin/env python3
"""聚合多个免费订阅 -> 去重清洗 -> 实测出站国家/IP类型 -> 按真实国家分组输出。"""
from __future__ import annotations

import concurrent.futures
import json
import re
import sys
import time
import urllib.request
from pathlib import Path

import yaml

from cfg_meta import (
    AU1RXX_BASE, AU1RXX_COUNTRIES, AUTO_MAX_NODES, LITE_EXCLUDED_PREFIX, MAX_NODE_LATENCY,
    SOURCES, UA,
    detect_country,
)
from probe import MAX_AUTO_LATENCY, probe_exits
from ip_info import classify_exit_ips, rebuild_name
from render import write_config

OUTPUT_DIR = Path(__file__).resolve().parent
US_WHITELIST_FILE = OUTPUT_DIR / "us_whitelist.txt"


def load_us_whitelist() -> set[str] | None:
    """读取美国节点白名单（节点名中第一个 " | " 之后的描述）。

    文件不存在或为空时不做限制；非空时只保留描述在白名单内的美国已验证节点。
    """
    path = US_WHITELIST_FILE
    if not path.is_file():
        return None
    items = set()
    for line in path.read_text(encoding="utf-8").splitlines():
        line = line.strip()
        if line and not line.startswith("#"):
            items.add(line)
    return items or None


def fetch(url: str) -> str | None:
    for attempt in range(2):
        try:
            req = urllib.request.Request(url, headers={"User-Agent": UA, "Accept": "*/*"})
            with urllib.request.urlopen(req, timeout=45) as resp:
                data = resp.read()
            if len(data) < 50:
                print(f"  ! 空响应({len(data)}B): {url}")
                return None
            return data.decode("utf-8-sig", errors="replace")
        except Exception as err:  # noqa: BLE001
            print(f"  ! 抓取失败(第{attempt + 1}次) {url}: {err}")
            time.sleep(2)
    return None


def fetch_all(entries, max_workers: int = 16) -> list[str | None]:
    """并发抓取全部来源（结果按 entries 原顺序返回），避免 31 个源串行等待。"""
    if not entries:
        return []
    results: list[str | None] = [None] * len(entries)
    with concurrent.futures.ThreadPoolExecutor(max_workers=min(max_workers, len(entries))) as pool:
        futures = {pool.submit(fetch, entry[1]): idx for idx, entry in enumerate(entries)}
        for fut in concurrent.futures.as_completed(futures):
            results[futures[fut]] = fut.result()
    return results


def as_port(value) -> int | None:
    if isinstance(value, bool):
        return None
    if isinstance(value, int):
        return value if 0 < value < 65536 else None
    if isinstance(value, str) and value.strip().isdigit():
        n = int(value.strip())
        return n if 0 < n < 65536 else None
    return None


_CONTROL = re.compile(r"[\x00-\x1f\x7f-\x9f]")
_CERT_VERIFY_KEY = "skip-cert-verify"
_KEY_SEPARATORS = re.compile(r"[^a-z0-9]+")


def _sanitize(value):
    if isinstance(value, str):
        return _CONTROL.sub("", value)
    if isinstance(value, list):
        return [_sanitize(v) for v in value]
    if isinstance(value, dict):
        return {str(_sanitize(k)): _sanitize(v) for k, v in value.items()}
    return value


def _normalize_cert_verify_key(p: dict) -> None:
    """把 skipCertVerify / skip_cert_verify 等别名统一为 skip-cert-verify。

    同时存在标准键与别名时以标准键为准；只规范键名，不改写来源里的值。
    """
    has_canonical = _CERT_VERIFY_KEY in p
    for key in list(p):
        if key == _CERT_VERIFY_KEY:
            continue
        if _KEY_SEPARATORS.sub("", str(key).lower()) == "skipcertverify":
            if not has_canonical:
                p[_CERT_VERIFY_KEY] = p[key]
                has_canonical = True
            p.pop(key)


def clean_proxy(raw) -> dict | None:
    if not isinstance(raw, dict):
        return None
    p = _sanitize(dict(raw))
    _normalize_cert_verify_key(p)
    name = str(p.get("name") or "").strip()
    ptype = str(p.get("type") or "").strip().lower()
    server = str(p.get("server") or "").strip()
    port = as_port(p.get("port"))
    if not name or not ptype or not server or port is None:
        return None
    p["name"] = " ".join(name.split())[:64] or ptype
    p["type"] = ptype
    p["server"] = server
    p["port"] = port
    # REALITY 依赖 uTLS 指纹：上游漏写 client-fingerprint 时补默认 chrome（已有指纹的保持不变），否则内核报错
    if p.get("reality-opts") and not p.get("client-fingerprint"):
        p["client-fingerprint"] = "chrome"
    return {k: v for k, v in p.items() if v is not None and v != ""}


def source_entries():
    entries = [(label, url, None) for label, url in SOURCES]
    for cc in AU1RXX_COUNTRIES:
        entries.append((f"Au1rxx-{cc}", AU1RXX_BASE.format(cc), cc))
    return entries


def strict_key(p: dict) -> str:
    return json.dumps({k: v for k, v in p.items() if k != "name"}, sort_keys=True, ensure_ascii=False, default=str)


def canon_key(p: dict) -> str:
    """同一个物理节点的身份 = 协议 + 服务器 + 端口。

    上游各源对同一节点常写出多种副本（账号、SNI、TLS 指纹、传输方式 tcp/raw/ws、
    cipher、alpn 等字段写法不同），统一归到同一个桶里，实测后只保留连接最好的副本。
    """
    return json.dumps({
        "type": str(p.get("type") or "").strip().lower(),
        "server": str(p.get("server") or "").strip().lower().rstrip("."),
        "port": p.get("port"),
    }, sort_keys=True, ensure_ascii=False)


def _pick_auto_names(entries: list[dict], limit: int) -> list[str]:
    """按延迟取 Top N；先要求双探测通过且不超时，无候选时逐级回退但始终限量。"""
    limit = max(1, limit)

    def ordered(items):
        def key(e):
            latency = e.get("latency")
            return (latency if latency is not None else 10**9, e["proxy"]["name"])
        return sorted(items, key=key)

    eligible = ordered([e for e in entries if e["ok"] and e["auto_eligible"]])
    if eligible:
        return [e["proxy"]["name"] for e in eligible[:limit]]
    verified = ordered([e for e in entries if e["ok"]])
    if verified:
        return [e["proxy"]["name"] for e in verified[:limit]]
    return sorted(e["proxy"]["name"] for e in entries)[:limit]


def main() -> int:
    buckets: dict[str, dict] = {}
    names_used: set[str] = set()
    stats: list[tuple[str, int]] = []
    t_start = time.time()

    entries = source_entries()
    t_fetch = time.time()
    texts = fetch_all(entries)
    fetch_sec = time.time() - t_fetch
    print(f"抓取 {len(entries)} 个来源耗时 {fetch_sec:.1f}s")

    for (label, url, forced_cc), text in zip(entries, texts):
        print(f"[{label}] {url}")
        if not text:
            stats.append((label, 0))
            continue
        try:
            doc = yaml.safe_load(text)
        except yaml.YAMLError as err:
            print(f"  ! YAML 解析失败: {err}")
            stats.append((label, 0))
            continue
        proxies = doc.get("proxies") if isinstance(doc, dict) else None
        if not isinstance(proxies, list):
            print("  ! 没有 proxies 列表")
            stats.append((label, 0))
            continue

        added_variants = 0
        for item in proxies:
            p = clean_proxy(item)
            if not p:
                continue
            sk = strict_key(p)
            ck = canon_key(p)
            b = buckets.setdefault(ck, {"variants": {}, "labels": set(), "forced_cc": forced_cc})
            if label not in b["labels"]:
                b["labels"].add(label)
            if sk not in b["variants"]:
                # 给每个严格变体分配唯一探测用名
                probe_name = p["name"]
                i = 2
                while probe_name in names_used:
                    probe_name = f"{p['name']} #{i}"
                    i += 1
                names_used.add(probe_name)
                # 探测副本统一开启 skip-cert-verify，避免自签/过期证书误杀；
                # 输出仍使用来源原始设置，不把探测用的宽松选项带进正式配置。
                vp = dict(p)
                vp["name"] = probe_name
                vp["skip-cert-verify"] = True
                b["variants"][sk] = (vp, label, p["name"], p)
                added_variants += 1
        stats.append((label, added_variants))
        print(f"  -> 读入 {len(proxies)}，新增待测变体 {added_variants}，累计唯一物理节点 {len(buckets)}")

    all_variants = [item[0] for b in buckets.values() for item in b["variants"].values()]
    if len(all_variants) < 10:
        print("可用节点太少，放弃本次输出", file=sys.stderr)
        return 1

    # 出站实测：真实出口 IP / 国家 / 延迟
    probe = probe_exits(all_variants)
    probing = bool(probe)

    exit_ips = set()
    if probing:
        for r in probe.values():
            if r and r[1] and r[0]:
                exit_ips.add(r[0])
    ip_type_map = classify_exit_ips(exit_ips) if exit_ips else {}

    verified_entries: list[tuple[dict, str, bool]] = []
    meta_entries: list[dict] = []
    renamed = 0
    typed = 0
    unverified = 0
    filtered_slow = 0
    filtered_us = 0
    us_whitelist = load_us_whitelist()

    for b in buckets.values():
        # 同一物理节点的多个副本里挑连接最好的：探测成功 > gstatic 204 通 > 延迟低
        best_vp = None
        best_rank = None
        for vp, _lbl, orig_name, orig_proxy in b["variants"].values():
            r = probe.get(vp["name"]) if probing else None
            if r and r[1]:
                ip, cc, ms, g_ok = r
                rank = (1, 1 if g_ok else 0, -int(ms))
                ok_flag, cc_out = True, cc
            elif probing:
                rank = (0, 0, 0)
                ok_flag, cc_out = False, ""
            else:
                # 未开启探测时的兜底（正常线上一定会探测）
                rank = (1, 1, 0)
                ok_flag, cc_out = True, b["forced_cc"] or detect_country(orig_name)
            if best_rank is None or rank > best_rank:
                best_rank = rank
                best_vp = (orig_name, ok_flag, cc_out, r, orig_proxy)

        orig_name, ok_flag, cc_out, r, orig_proxy = best_vp
        # 丢弃实测延迟超过阈值的节点（超时/未验证节点没有延迟数据，仍放进未验证组）
        if probing and ok_flag and r and r[1] and r[2] > MAX_NODE_LATENCY:
            filtered_slow += 1
            continue
        p = dict(orig_proxy)
        p["name"] = orig_name
        it = ip_type_map.get(r[0], "") if (r and r[1]) else ""
        orig_label_cc = b["forced_cc"] or detect_country(orig_name)
        if ok_flag:
            if cc_out != orig_label_cc:
                renamed += 1
            if it:
                typed += 1
            p["name"] = rebuild_name(orig_name, cc_out, it)
        elif probing:
            unverified += 1
        if ok_flag and cc_out == "US" and us_whitelist is not None:
            suffix = p["name"].split(" | ", 1)[1] if " | " in p["name"] else p["name"]
            if suffix not in us_whitelist:
                filtered_us += 1
                continue
        verified_entries.append((p, cc_out, ok_flag))
        if not ok_flag:
            auto_eligible = False
        elif probing:
            auto_eligible = bool(r and r[1] and r[3] and r[2] <= MAX_AUTO_LATENCY)
        else:
            auto_eligible = True
        meta_entries.append({
            "proxy": p,
            "ok": ok_flag,
            "latency": r[2] if (r and r[1]) else None,
            "gstatic_ok": bool(r and r[1] and r[3]) if probing else True,
            "auto_eligible": auto_eligible,
            "lite_keep": not all(lbl.startswith(LITE_EXCLUDED_PREFIX) for lbl in b["labels"]),
        })

    # 改名后可能出现重名，再兜一次唯一化
    seen_names: set[str] = set()
    for p, _, _ in verified_entries:
        base = p["name"]
        n = base
        i = 2
        while n in seen_names:
            n = f"{base} {i}"
            i += 1
        p["name"] = n
        seen_names.add(n)

    auto_names_ordered = _pick_auto_names(meta_entries, AUTO_MAX_NODES)
    eligible_count = sum(1 for e in meta_entries if e["ok"] and e["auto_eligible"])

    latency_by_id = {id(e["proxy"]): e["latency"] for e in meta_entries}
    gstatic_by_id = {id(e["proxy"]): e["gstatic_ok"] for e in meta_entries}
    lite_by_id = {id(e["proxy"]): e["lite_keep"] for e in meta_entries}

    def _display_key(entry):
        p, _cc, ok = entry
        lat = latency_by_id.get(id(p))
        return (0 if ok else 1, 0 if gstatic_by_id.get(id(p)) else 1,
                lat if lat is not None else 10**9, p["name"])

    # 各国分组、住宅宽带组内：先放双探测达标的，再按探测延迟从低到高排列，方便手动选择
    verified_entries.sort(key=_display_key)

    write_config(OUTPUT_DIR / "clash.yaml", verified_entries, auto_names_ordered, probing)
    lite = [entry for entry in verified_entries if lite_by_id.get(id(entry[0]))]
    write_config(OUTPUT_DIR / "clash-lite.yaml", lite, auto_names_ordered, probing)

    print("各来源新增待测变体:", ", ".join(f"{k}={v}" for k, v in stats))
    print(f"去重结果：物理节点 {len(buckets)} 个（合并前待测变体 {len(all_variants)} 个）")
    print(f"AUTO：入选 {len(auto_names_ordered)} 个（上限 {AUTO_MAX_NODES}，双探测达标候选 {eligible_count} 个，按延迟升序）")
    print(f"出站实测：已验证 {len(verified_entries) - unverified} 个（带IP类型 {typed} 个），"
          f"未验证 {unverified} 个，修正国家分组 {renamed} 个，过滤延迟>{MAX_NODE_LATENCY}ms {filtered_slow} 个，"
          f"过滤美国白名单外 {filtered_us} 个")
    print(f"耗时统计：抓取 {fetch_sec:.1f}s，总计 {time.time() - t_start:.1f}s")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
