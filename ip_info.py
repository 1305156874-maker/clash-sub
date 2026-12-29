"""IP 类型识别与节点名重写。"""
from __future__ import annotations

import concurrent.futures
import json
from collections import Counter
import os
import re
import time
import urllib.request
from pathlib import Path

from cfg_meta import COUNTRIES, UA, CN_NAME_TO_CODE, country_meta

IP_CACHE_FILE = Path(os.environ.get("IP_CACHE_FILE", str(Path(__file__).resolve().parent / "ip_type_cache.json")))
IP_CACHE_TTL = 7 * 86400       # 出口 IP 类型缓存有效期（7 天）
IP_CACHE_KEEP = 30 * 86400     # 超过 30 天未再出现的缓存记录清理掉
IP_LOOKUP_WORKERS = 24
UNVERIFIED_GROUP = "❓ 未验证"
IP_TYPES = ("住宅", "机房", "移动", "商宽", "其他")
_CN_NAMES_SORTED = sorted(CN_NAME_TO_CODE, key=len, reverse=True)


def rebuild_name(name: str, cc: str, ip_type: str = "") -> str:
    """重写前缀为「国旗 国家·IP类型 | 原描述」，并保证前缀永远不会被长度截断。"""
    flag, cn = country_meta(cc)
    tag = ip_type if ip_type in IP_TYPES else ""
    prefix = f"{flag} {cn}" + (f"·{tag}" if tag else "")

    rest = name.strip()
    m = re.match(r"^[\U0001F1E6-\U0001F1FF]{2}\s*", rest)
    if m:
        rest = rest[m.end():]
    stripped = False
    for zh in _CN_NAMES_SORTED:
        if rest.startswith(zh) and (len(rest) == len(zh) or rest[len(zh)] in " |-_/·"):
            rest = rest[len(zh):].lstrip(" |-_/·")
            stripped = True
            break
    if not stripped:
        m2 = re.match(r"^([A-Za-z]{2})(?=[\s\-_])[\s\-_]+", rest)
        if m2 and m2.group(1).upper() in COUNTRIES:
            rest = rest[m2.end():]
    # 去掉残留的「·机房」之类的旧标签（保证重复调用也不会叠加）
    rest = re.sub(r"^[·\s]*(住宅|机房|移动|商宽|其他)(?=\s*[|/_\-·]|\s*$)\s*[|/_\-·]*\s*", "", rest)
    rest = rest.strip(" |-_/·") or "节点"

    head = f"{prefix} | "
    return head + rest[:max(8, 64 - len(head))]


_HOSTING_KW = (
    "hosting", "datacenter", "data center", "data-centre", "data centre", "cloud", "server",
    "compute", "amazon", "aws", "google", "microsoft", "azure", "oracle", "digitalocean",
    "vultr", "choopa", "linode", "akamai", "ovh", "hetzner", "leaseweb", "contabo", "alibaba",
    "aliyun", "tencent", "huawei", "baidu", "ucloud", "volcengine", "bytedance", "cloudflare",
    "fastly", "zenlayer", "m247", "cogent", "colocation", "rackspace", "scaleway", "kamatera",
    "ipxo", "datacamp", "cdn",
)


_MOBILE_KW = (
    "china mobile", "chinamobile", "mobile communication", "mobile network", "cellular",
    "wireless", "t-mobile", "tmobile", "verizon wireless",
)


_MOBILE_ACRONYM = re.compile(r"\b(4g|5g|lte|gsm)\b")


_RESIDENTIAL_KW = (
    "telecom", "unicom", "telekom", "comcast", "verizon", "at&t", "charter", "spectrum",
    "orange", "vodafone", "telefonica", "movistar", "telstra", "optus", "softbank", "ntt",
    "kddi", "docomo", "broadband", "fiber", "ftth", "cable", "jaso",
)


def classify_ip_type(type_code: str, org_text: str, hosting_flag=None, mobile_flag=None) -> str:
    text = (org_text or "").lower()
    ctype = (type_code or "").strip().lower()
    if mobile_flag is True or ctype == "mobile" or any(k in text for k in _MOBILE_KW) or _MOBILE_ACRONYM.search(text):
        return "移动"
    if hosting_flag is True or ctype == "hosting" or any(k in text for k in _HOSTING_KW):
        return "机房"
    if ctype == "business":
        return "商宽"
    if ctype == "isp" or any(k in text for k in _RESIDENTIAL_KW):
        return "住宅"
    if hosting_flag is False and mobile_flag is False:
        return "住宅"
    return ""


def _open_json(url: str, timeout: float):
    req = urllib.request.Request(url, headers={"User-Agent": UA, "Accept": "application/json"})
    with urllib.request.urlopen(req, timeout=timeout) as resp:
        return json.loads(resp.read().decode("utf-8", "replace"))


def _lookup_ip_one(ip: str) -> tuple[str, str]:
    """返回 (类型标签, 简短 ISP/组织名)；全部查询失败时标签为空字符串。"""
    # 1) ipwho.is（HTTPS，自带 connection.type: hosting / isp / business）
    try:
        data = _open_json(f"https://ipwho.is/{ip}?fields=success,connection", 6)
        conn = data.get("connection") or {}
        if isinstance(conn, dict) and conn:
            ctype = str(conn.get("type") or "")
            org_text = f"{conn.get('org') or ''} {conn.get('isp') or ''} {conn.get('domain') or ''}"
            label = classify_ip_type(ctype, org_text)
            org = " ".join(str(conn.get("org") or conn.get("isp") or "").split())[:24]
            if label and label != "商宽":
                return label, org
    except Exception:  # noqa: BLE001
        pass

    # 2) ip-api.com 单查（有精确的 hosting / mobile 布尔字段）
    try:
        data = _open_json(
            f"http://ip-api.com/json/{ip}?fields=status,hosting,mobile,isp,org,as", 5)
        if data.get("status") == "success":
            org = str(data.get("org") or data.get("isp") or "")
            label = classify_ip_type("", f"{org} {data.get('as') or ''}",
                                     data.get("hosting"), data.get("mobile"))
            if label:
                return label, " ".join(org.split())[:24]
    except Exception:  # noqa: BLE001
        pass

    # 3) api.ipapi.is 兜底（靠 company / asn 名称关键字判断）
    try:
        data = _open_json(f"https://api.ipapi.is/?q={ip}", 6)
        text = f"{data.get('company') or ''} {data.get('asn') or ''}"
        label = classify_ip_type("", text)
        if label:
            return label, " ".join(str(data.get("company") or "").split())[:24]
    except Exception:  # noqa: BLE001
        pass
    return "", ""


def classify_exit_ips(ips: set[str]) -> dict[str, str]:
    """批量识别出口 IP 类型，带 7 天磁盘缓存（避免每小时重复请求触发第三方限流）。"""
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
        if isinstance(rec, dict) and rec.get("type") and now - float(rec.get("ts", 0)) < IP_CACHE_TTL:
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
                    cache[ip] = {"type": label, "org": org, "ts": int(now)}
                elif isinstance(cache.get(ip), dict) and cache[ip].get("type"):
                    # 重新查询失败（如限流）时保留旧类型，避免节点标签突然消失
                    mapping[ip] = cache[ip]["type"]

    # 清理超期记录并写回缓存文件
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

