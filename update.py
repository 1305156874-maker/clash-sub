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
    return {k: v for k, v in p.items() if v is not None and v != ""}


def source_entries():
    entries = [(label, url, None) for label, url in SOURCES]
    for cc in AU1RXX_COUNTRIES:
        entries.append((f"Au1rxx-{cc}", AU1RXX_BASE.format(cc), cc))
    return entries


def main() -> int:
    seen: dict[str, tuple[dict, str, str]] = {}
    names: set[str] = set()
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

        added = 0
        for item in proxies:
            p = clean_proxy(item)
            if not p:
                continue
            cc = forced_cc or detect_country(p["name"])
            if forced_cc and cc in COUNTRIES and not flag_code(p["name"]):
                flag, cn = COUNTRIES[cc]
                p["name"] = f"{flag} {cn} | {p['name']}"[:64]
            key_src = {k: v for k, v in p.items() if k != "name"}
            key = json.dumps(key_src, sort_keys=True, ensure_ascii=False, default=str)
            if key in seen:
                continue
            base = p["name"]
            name = base
            i = 2
            while name in names:
                name = f"{base} {i}"
                i += 1
            p["name"] = name
            names.add(name)
            seen[key] = (p, label, cc)
            added += 1
        stats.append((label, added))
        print(f"  -> 读入 {len(proxies)}，新增 {added}，累计 {len(seen)}")

    entries = [(p, cc) for p, _, cc in seen.values()]
    if len(entries) < 10:
        print("可用节点太少，放弃本次输出", file=sys.stderr)
        return 1

    # 出站实测：真实出口 IP / 国家 / 延迟
    probe = probe_exits([p for p, _ in entries])
    probing = bool(probe)

    exit_ips = set()
    if probing:
        for p, _ in entries:
            r = probe.get(p["name"])
            if r and r[1] and r[0]:
                exit_ips.add(r[0])
    ip_type_map = classify_exit_ips(exit_ips) if exit_ips else {}

    verified_entries: list[tuple[dict, str, bool]] = []
    auto_ids: set[int] = set()
    renamed = 0
    typed = 0
    unverified = 0
    for p, name_cc in entries:
        r = probe.get(p["name"]) if probing else None
        if r and r[1]:
            ip, cc, ms, gstatic_ok = r
            it = ip_type_map.get(ip, "")
            if cc != name_cc or cc != detect_country(p["name"]):
                renamed += 1
            if it:
                typed += 1
            p["name"] = rebuild_name(p["name"], cc, it)
            verified_entries.append((p, cc, True))
            # 只把既通过 Cloudflare 又通过 gstatic 204、且探测不慢的节点放进 AUTO
            if gstatic_ok and ms <= MAX_AUTO_LATENCY:
                auto_ids.add(id(p))
        elif probing:
            verified_entries.append((p, "", False))
            unverified += 1
        else:
            verified_entries.append((p, name_cc, True))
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

    auto_names_ordered = [p["name"] for p, _, _ in verified_entries if id(p) in auto_ids]

    write_config(OUTPUT_DIR / "clash.yaml", verified_entries, auto_names_ordered, probing)
    lite = [(p, cc, ok) for (p, cc, ok), (_, label, _) in zip(verified_entries, seen.values())
            if not label.startswith(LITE_EXCLUDED_PREFIX)]
    write_config(OUTPUT_DIR / "clash-lite.yaml", lite, auto_names_ordered, probing)

    print("各来源新增:", ", ".join(f"{k}={v}" for k, v in stats))
    print(f"出站实测：已验证 {len(verified_entries) - unverified} 个（带IP类型 {typed} 个，进AUTO {len(auto_names_ordered)} 个），"
          f"未验证 {unverified} 个，修正国家分组 {renamed} 个")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
