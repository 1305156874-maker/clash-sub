"""出口 IP 类型多源交叉识别（参考 FlClash 多数据源共识口径）。"""
from __future__ import annotations

import json
import re
import urllib.request

UA = "Mozilla/5.0 (compatible; clash-sub-mirror/1.0)"

_HOSTING_KW = (
    "hosting", "datacenter", "data center", "data-centre", "data centre", "cloud", "server",
    "compute", "amazon", "aws", "google", "microsoft", "azure", "oracle", "digitalocean",
    "vultr", "choopa", "linode", "akamai", "ovh", "hetzner", "leaseweb", "contabo", "alibaba",
    "aliyun", "tencent", "huawei", "baidu", "ucloud", "volcengine", "bytedance", "cloudflare",
    "fastly", "zenlayer", "m247", "cogent", "colocation", "rackspace", "scaleway", "kamatera",
    "ipxo", "datacamp", "cdn", "aruba networks", "gsl networks", "maxcy network", "diamond ip",
)
_MOBILE_KW = (
    "china mobile", "chinamobile", "mobile communication", "mobile network", "cellular",
    "wireless", "t-mobile", "tmobile", "verizon wireless",
)
_MOBILE_ACRONYM = re.compile(r"\b(4g|5g|lte|gsm)\b")
_RESIDENTIAL_KW = (
    "telecom", "unicom", "telekom", "comcast", "verizon", "at&t", "charter", "spectrum",
    "orange", "vodafone", "telefonica", "movistar", "telstra", "optus", "softbank", "ntt",
    "kddi", "docomo", "broadband", "fiber", "ftth", "cable",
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


def _ipquery_flags(ip: str) -> tuple[bool | None, bool | None]:
    """用 ipquery 查 is_datacenter / is_mobile（与 FlClash 同源）。"""
    try:
        d = _open_json(f"https://api.ipquery.io/{ip}?format=json", 5)
        risk = d.get("risk") or {}
        dc, mb = risk.get("is_datacenter"), risk.get("is_mobile")
        return (dc if isinstance(dc, bool) else None), (mb if isinstance(mb, bool) else None)
    except Exception:  # noqa: BLE001
        return None, None


def _ipapi_flags(ip: str) -> tuple[bool | None, bool | None, str]:
    try:
        d = _open_json(f"http://ip-api.com/json/{ip}?fields=status,hosting,mobile,isp,org,as", 5)
        if d.get("status") == "success":
            h, m = d.get("hosting"), d.get("mobile")
            org = str(d.get("org") or d.get("isp") or d.get("as") or "")
            return (h if isinstance(h, bool) else None), (m if isinstance(m, bool) else None), org
    except Exception:  # noqa: BLE001
        pass
    return None, None, ""


def _lookup_ip_one(ip: str) -> tuple[str, str]:
    """返回 (类型标签, 简短 ISP 名)。交叉核对机房标志，避免把机房段误标成住宅。"""
    ctype, org_text, org_short = "", "", ""
    try:
        data = _open_json(f"https://ipwho.is/{ip}?fields=success,connection", 6)
        conn = data.get("connection") or {}
        if isinstance(conn, dict):
            ctype = str(conn.get("type") or "")
            org_text = f"{conn.get('org') or ''} {conn.get('isp') or ''} {conn.get('domain') or ''}"
            org_short = " ".join(str(conn.get("org") or conn.get("isp") or "").split())[:24]
    except Exception:  # noqa: BLE001
        pass

    if classify_ip_type(ctype, org_text) == "移动":
        return "移动", org_short

    dc_flag, mb_flag = _ipquery_flags(ip)
    if mb_flag is True:
        return "移动", org_short
    if dc_flag is True:
        return "机房", org_short

    label = classify_ip_type(ctype, org_text)
    if label == "住宅":
        if dc_flag is False:
            return label, org_short
        h_flag, m_flag, org2 = _ipapi_flags(ip)
        if m_flag is True:
            return "移动", org_short or " ".join(org2.split())[:24]
        if h_flag is True:
            return "机房", org_short or " ".join(org2.split())[:24]
        return label, org_short
    if label and label != "商宽":
        return label, org_short

    h_flag, m_flag, org2 = _ipapi_flags(ip)
    org_short = org_short or " ".join(org2.split())[:24]
    if m_flag is True:
        return "移动", org_short
    if h_flag is True:
        return "机房", org_short
    if label == "商宽":
        return "商宽", org_short

    try:
        data = _open_json(f"https://api.ipapi.is/?q={ip}", 6)
        comp = data.get("company")
        comp_txt = comp.get("name", "") if isinstance(comp, dict) else str(comp or "")
        txt = f"{comp_txt} {data.get('asn') or ''}"
        l2 = classify_ip_type("", txt, data.get("is_datacenter"), data.get("is_mobile"))
        if l2:
            return l2, org_short or comp_txt[:24]
    except Exception:  # noqa: BLE001
        pass
    return "", org_short
