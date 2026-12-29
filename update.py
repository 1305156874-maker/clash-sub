#!/usr/bin/env python3
"""聚合多个免费订阅 -> 去重清洗 -> 实测出站国家/IP类型 -> 按真实国家分组输出。"""
from __future__ import annotations

import json
import re
import sys
import time
import urllib.request
from pathlib import Path

import yaml

from cfg_meta import (
    AU1RXX_BASE, AU1RXX_COUNTRIES, COUNTRIES, LITE_EXCLUDED_PREFIX, SOURCES, UA,
    detect_country, flag_code,
)
from probe import MAX_AUTO_LATENCY, probe_exits
from ip_info import classify_exit_ips, rebuild_name
from render import write_config

OUTPUT_DIR = Path(__file__).resolve().parent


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


def _sanitize(value):
    if isinstance(value, str):
        return _CONTROL.sub("", value)
    if isinstance(value, list):
        return [_sanitize(v) for v in value]
    if isinstance(value, dict):
        return {str(_sanitize(k)): _sanitize(v) for k, v in value.items()}
    return value


def clean_proxy(raw) -> dict | None:
    if not isinstance(raw, dict):
        return None
    p = _sanitize(dict(raw))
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
    # REALITY 必须依赖 uTLS 指纹：上游漏写 client-fingerprint 时补默认 chrome，否则内核加载报错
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
    """归一化同一物理节点的书写差异（证书跳过、SNI 别名、默认值差异），用于合并重复节点。"""
    d = {k: v for k, v in p.items() if k != "name"}
    # sni 与 servername 统一为一个键
    sni = d.get("sni") or d.get("servername")
    d.pop("sni", None)
    d.pop("servername", None)
    if sni:
        d["sni"] = str(sni).lower()
    # 这些字段属于显示/默认参数差异，不改变服务器与账号身份
    for k in ("skip-cert-verify", "udp", "xudp", "packet-encoding", "client-fingerprint",
              "alterId", "auth_str", "up", "down", "tfo"):
        d.pop(k, None)
    if d.get("auth-str") and not d.get("password") and d.get("type") == "hysteria2":
        d["password"] = d.pop("auth-str")
    if d.get("network") == "tcp":
        d.pop("network", None)  # 默认传输即 tcp
    return json.dumps(d, sort_keys=True, ensure_ascii=False, default=str)


def main() -> int:
    buckets: dict[str, dict] = {}
    names_used: set[str] = set()
    stats: list[tuple[str, int]] = []

    for label, url, forced_cc in source_entries():
        print(f"[{label}] {url}")
        text = fetch(url)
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
                vp = dict(p)
                vp["name"] = probe_name
                # 自签/过期证书统一在探测副本里开启 skip-cert-verify，避免因参数写法差异误杀
                vp["skip-cert-verify"] = True
                b["variants"][sk] = (vp, label, p["name"])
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
    auto_ids: set[int] = set()
    lite_keep: list[bool] = []
    renamed = 0
    typed = 0
    unverified = 0

    for b in buckets.values():
        # 同一物理节点的多个副本里挑连接最好的：探测成功 > gstatic 204 通 > 延迟低
        best_vp = None
        best_rank = None
        for vp, _lbl, orig_name in b["variants"].values():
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
                best_vp = (orig_name, ok_flag, cc_out, r, vp)

        orig_name, ok_flag, cc_out, r, vp = best_vp
        p = dict(vp)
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
        verified_entries.append((p, cc_out, ok_flag))
        lite_keep.append(not all(lbl.startswith(LITE_EXCLUDED_PREFIX) for lbl in b["labels"]))
        if ok_flag and (not probing or (r and r[3] and r[2] <= MAX_AUTO_LATENCY)):
            auto_ids.add(id(p))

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

    auto_names_ordered = [p["name"] for p, _, ok in verified_entries if id(p) in auto_ids and ok]

    write_config(OUTPUT_DIR / "clash.yaml", verified_entries, auto_names_ordered, probing)
    lite = [(p, cc, ok) for (p, cc, ok), keep in zip(verified_entries, lite_keep) if keep]
    write_config(OUTPUT_DIR / "clash-lite.yaml", lite, auto_names_ordered, probing)

    print("各来源新增待测变体:", ", ".join(f"{k}={v}" for k, v in stats))
    print(f"去重结果：物理节点 {len(buckets)} 个（合并前待测变体 {len(all_variants)} 个）")
    print(f"出站实测：已验证 {len(verified_entries) - unverified} 个（带IP类型 {typed} 个，进AUTO {len(auto_names_ordered)} 个），"
          f"未验证 {unverified} 个，修正国家分组 {renamed} 个")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
