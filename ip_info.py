"""节点命名与出口 IP 类型批量缓存管理。"""
from __future__ import annotations

import concurrent.futures
import json
from collections import Counter
import os
import re
import time
from pathlib import Path

from cfg_meta import COUNTRIES, CN_NAME_TO_CODE, country_meta
from ip_lookup import _lookup_ip_one

IP_CACHE_FILE = Path(os.environ.get("IP_CACHE_FILE", str(Path(__file__).resolve().parent / "ip_type_cache.json")))
IP_CACHE_TTL = 7 * 86400
IP_CACHE_KEEP = 30 * 86400
IP_LOOKUP_WORKERS = 12
CACHE_VER = 2
UNVERIFIED_GROUP = "❓ 未验证"
IP_TYPES = ("住宅", "机房", "移动", "商宽", "其他")
_CN_NAMES_SORTED = sorted(CN_NAME_TO_CODE, key=len, reverse=True)


def rebuild_name(name: str, cc: str, ip_type: str = "") -> str:
    """重写前缀为「国旗 国家·IP类型 | 原描述」，并保证前缀永远不会被长度截断。"""
    flag, cn = country_meta(cc)
    tag = ip_type if ip_type in IP_TYPES else ""
    prefix = f"{flag} {cn}" + (f"·{tag}" if tag else "")

    rest = name.strip()
    if len(rest) >= 2 and all(0x1F1E6 <= ord(c) <= 0x1F1FF for c in rest[:2]):
        rest = rest[2:].lstrip(" ")
    stripped = False
    for zh in _CN_NAMES_SORTED:
        if rest.startswith(zh) and (len(rest) == len(zh) or rest[len(zh)] in " |-_/·"):
            rest = rest[len(zh):].lstrip(" |-_/·")
            stripped = True
            break
    if not stripped:
        m2 = re.match(r"^([A-Za-z]{2})(?=[ |_\-_])[ |_\-_]+", rest)
        if m2 and m2.group(1).upper() in COUNTRIES:
            rest = rest[m2.end():]
    rest = re.sub(r"^[· ]*(住宅|机房|移动|商宽|其他)(?=[ |/_\-·]|$)[ |/_\-·]*", "", rest)
    rest = rest.strip(" |-_/·") or "节点"

    head = f"{prefix} | "
    return head + rest[:max(8, 64 - len(head))]


def classify_exit_ips(ips: set[str]) -> dict[str, str]:
    """批量识别出口 IP 类型，带磁盘缓存（版本号不符或过期时重查）。"""
    now = time.time()
    cache: dict = {}
    if IP_CACHE_FILE.is_file():
        try:
            raw = json.loads(IP_CACHE_FILE.read_text(encoding="utf-8"))
            if isinstance(raw, dict):
                cache = raw
        except Exception:  # noqa: BLE001
            pass

    mapping: dict[str, str] = {}
    missing: list[str] = []
    for ip in sorted(ips):
        rec = cache.get(ip)
        if (isinstance(rec, dict) and rec.get("type") and rec.get("v") == CACHE_VER
                and now - float(rec.get("ts", 0)) < IP_CACHE_TTL):
            mapping[ip] = rec["type"]
        else:
            missing.append(ip)

    queried = 0
    if missing:
        with concurrent.futures.ThreadPoolExecutor(max_workers=IP_LOOKUP_WORKERS) as pool:
            futures = {pool.submit(_lookup_ip_one, ip): ip for ip in missing}
            for fut in concurrent.futures.as_completed(futures):
                ip = futures[fut]
                try:
                    label, org = fut.result()
                except Exception:  # noqa: BLE001
                    label, org = "", ""
                queried += 1
                if label:
                    mapping[ip] = label
                    cache[ip] = {"type": label, "org": org, "ts": int(now), "v": CACHE_VER}
                elif isinstance(cache.get(ip), dict) and cache[ip].get("type") in ("机房", "移动"):
                    # 重查失败时只保留高置信标签；旧「住宅」未复核前不再沿用，下轮自动重试
                    mapping[ip] = cache[ip]["type"]

    fresh_cache = {
        k: v for k, v in cache.items()
        if isinstance(v, dict) and v.get("type") and now - float(v.get("ts", 0)) < IP_CACHE_KEEP
    }
    try:
        IP_CACHE_FILE.write_text(
            json.dumps(fresh_cache, ensure_ascii=False, sort_keys=True, separators=(",", ":")),
            encoding="utf-8")
    except Exception as err:  # noqa: BLE001
        print(f"  ! 写 IP 类型缓存失败（不影响生成）: {err}")

    dist = Counter(mapping.values())
    print(f"  IP 类型识别：去重后 {len(ips)} 个出口 IP（缓存命中 {len(ips) - len(missing)}，新查询 {queried}），分布 "
          + ", ".join(f"{k}={dist.get(k, 0)}" for k in IP_TYPES if dist.get(k)))
    return mapping
