#!/usr/bin/env python3
"""聚合多个公开免费 Clash 订阅 -> 去重、清洗、按国家分组 -> 输出 clash.yaml。

只在 GitHub Actions 里跑，也可以本地 `python update.py` 手动生成一次。
"""
from __future__ import annotations

import json
import re
import sys
import time
import urllib.request
from pathlib import Path

import yaml

SOURCES = [
    # (名字, 订阅地址)
    ("Free-Nodes", "https://735754647.github.io/Free-Nodes/clash.yaml"),
    ("proxypool", "https://raw.githubusercontent.com/snakem982/proxypool/main/source/clash-meta-2.yaml"),
    ("shaoyouvip", "https://raw.githubusercontent.com/shaoyouvip/free/main/mihomo.yaml"),
    ("zhuhaiuk", "https://raw.githubusercontent.com/zhuhaiuk/free-nodes/main/clash_config.yaml"),
    ("haiwanai", "https://raw.githubusercontent.com/haiwanai/free-nodes/main/sub.yaml"),
    ("ermaozi", "https://raw.githubusercontent.com/ermaozi01/free_clash_vpn/main/subscribe/clash.yml"),
    ("FreeHarbor", "https://raw.githubusercontent.com/Leechuihui/FreeHarbor/main/clients/clash.yaml"),
]

# Au1rxx 的主文件节点名不带国家（如 vless-123456），改用它的按国家拆分文件，顺便拿到国家信息
AU1RXX_BASE = "https://raw.githubusercontent.com/Au1rxx/free-vpn-subscriptions/main/output/by-country/clash-{}.yaml"
AU1RXX_COUNTRIES = [
    "AU", "BE", "CA", "CH", "CO", "DE", "FR", "GB", "HK", "ID", "IT",
    "JP", "KR", "MX", "MY", "NL", "NZ", "SG", "TH", "TW", "US",
]

OUTPUT_DIR = Path(__file__).resolve().parent
LITE_EXCLUDED_PREFIX = "Au1rxx"  # 超大规模来源，从精简版中排除
UA = "Mozilla/5.0 (compatible; clash-sub-mirror/1.0)"

# ISO 代码 -> (国旗 emoji, 中文名)
COUNTRIES = {
    "HK": ("🇭🇰", "香港"), "TW": ("🇹🇼", "台湾"), "MO": ("🇲🇴", "澳门"), "CN": ("🇨🇳", "中国"),
    "JP": ("🇯🇵", "日本"), "KR": ("🇰🇷", "韩国"), "SG": ("🇸🇬", "新加坡"), "US": ("🇺🇸", "美国"),
    "GB": ("🇬🇧", "英国"), "DE": ("🇩🇪", "德国"), "FR": ("🇫🇷", "法国"), "NL": ("🇳🇱", "荷兰"),
    "CA": ("🇨🇦", "加拿大"), "AU": ("🇦🇺", "澳大利亚"), "RU": ("🇷🇺", "俄罗斯"), "TR": ("🇹🇷", "土耳其"),
    "IN": ("🇮🇳", "印度"), "BR": ("🇧🇷", "巴西"), "AR": ("🇦🇷", "阿根廷"), "VN": ("🇻🇳", "越南"),
    "TH": ("🇹🇭", "泰国"), "MY": ("🇲🇾", "马来西亚"), "ID": ("🇮🇩", "印尼"), "PH": ("🇵🇭", "菲律宾"),
    "MX": ("🇲🇽", "墨西哥"), "ZA": ("🇿🇦", "南非"), "IL": ("🇮🇱", "以色列"), "AE": ("🇦🇪", "阿联酋"),
    "CH": ("🇨🇭", "瑞士"), "SE": ("🇸🇪", "瑞典"), "FI": ("🇫🇮", "芬兰"), "NO": ("🇳🇴", "挪威"),
    "PL": ("🇵🇱", "波兰"), "ES": ("🇪🇸", "西班牙"), "IT": ("🇮🇹", "意大利"), "AT": ("🇦🇹", "奥地利"),
    "BE": ("🇧🇪", "比利时"), "IE": ("🇮🇪", "爱尔兰"), "PT": ("🇵🇹", "葡萄牙"), "CZ": ("🇨🇿", "捷克"),
    "UA": ("🇺🇦", "乌克兰"), "KZ": ("🇰🇿", "哈萨克"), "NZ": ("🇳🇿", "新西兰"), "RO": ("🇷🇴", "罗马尼亚"),
    "HU": ("🇭🇺", "匈牙利"), "GR": ("🇬🇷", "希腊"), "DK": ("🇩🇰", "丹麦"), "EE": ("🇪🇪", "爱沙尼亚"),
    "LV": ("🇱🇻", "拉脱维亚"), "LT": ("🇱🇹", "立陶宛"), "BG": ("🇧🇬", "保加利亚"), "RS": ("🇷🇸", "塞尔维亚"),
    "HR": ("🇭🇷", "克罗地亚"), "SK": ("🇸🇰", "斯洛伐克"), "SI": ("🇸🇮", "斯洛文尼亚"), "BY": ("🇧🇾", "白俄罗斯"),
    "GE": ("🇬🇪", "格鲁吉亚"), "AM": ("🇦🇲", "亚美尼亚"), "AZ": ("🇦🇿", "阿塞拜疆"), "PK": ("🇵🇰", "巴基斯坦"),
    "BD": ("🇧🇩", "孟加拉"), "LK": ("🇱🇰", "斯里兰卡"), "MM": ("🇲🇲", "缅甸"), "KH": ("🇰🇭", "柬埔寨"),
    "LA": ("🇱🇦", "老挝"), "MN": ("🇲🇳", "蒙古"), "NP": ("🇳🇵", "尼泊尔"), "SA": ("🇸🇦", "沙特"),
    "EG": ("🇪🇬", "埃及"), "NG": ("🇳🇬", "尼日利亚"), "KE": ("🇰🇪", "肯尼亚"), "CL": ("🇨🇱", "智利"),
    "CO": ("🇨🇴", "哥伦比亚"), "PE": ("🇵🇪", "秘鲁"), "QA": ("🇶🇦", "卡塔尔"), "KW": ("🇰🇼", "科威特"),
    "OM": ("🇴🇲", "阿曼"), "JO": ("🇯🇴", "约旦"), "LB": ("🇱🇧", "黎巴嫩"), "CY": ("🇨🇾", "塞浦路斯"),
    "IS": ("🇮🇸", "冰岛"), "LU": ("🇱🇺", "卢森堡"), "MD": ("🇲🇩", "摩尔多瓦"), "UY": ("🇺🇾", "乌拉圭"),
    "CR": ("🇨🇷", "哥斯达黎加"), "PA": ("🇵🇦", "巴拿马"), "IR": ("🇮🇷", "伊朗"), "IQ": ("🇮🇶", "伊拉克"),
    "BH": ("🇧🇭", "巴林"), "AL": ("🇦🇱", "阿尔巴尼亚"), "MK": ("🇲🇰", "北马其顿"), "BA": ("🇧🇦", "波黑"),
    "ME": ("🇲🇪", "黑山"), "MT": ("🇲🇹", "马耳他"), "AF": ("🇦🇫", "阿富汗"), "UZ": ("🇺🇿", "乌兹别克"),
    "KG": ("🇰🇬", "吉尔吉斯"), "TJ": ("🇹🇯", "塔吉克"), "TM": ("🇹🇲", "土库曼"), "DZ": ("🇩🇿", "阿尔及利亚"),
    "MA": ("🇲🇦", "摩洛哥"), "TN": ("🇹🇳", "突尼斯"), "ET": ("🇪🇹", "埃塞俄比亚"), "TZ": ("🇹🇿", "坦桑尼亚"),
    "GH": ("🇬🇭", "加纳"), "SN": ("🇸🇳", "塞内加尔"), "CM": ("🇨🇲", "喀麦隆"), "CI": ("🇨🇮", "科特迪瓦"),
    "MU": ("🇲🇺", "毛里求斯"), "RE": ("🇷🇪", "留尼汪"), "BN": ("🇧🇳", "文莱"), "FJ": ("🇫🇯", "斐济"),
    "PG": ("🇵🇬", "巴布亚新几内亚"), "GU": ("🇬🇺", "关岛"), "PR": ("🇵🇷", "波多黎各"), "VE": ("🇻🇪", "委内瑞拉"),
    "EC": ("🇪🇨", "厄瓜多尔"), "PY": ("🇵🇾", "巴拉圭"), "BO": ("🇧🇴", "玻利维亚"), "DO": ("🇩🇴", "多米尼加"),
    "GT": ("🇬🇹", "危地马拉"), "HN": ("🇭🇳", "洪都拉斯"), "SV": ("🇸🇻", "萨尔瓦多"), "NI": ("🇳🇮", "尼加拉瓜"),
    "BS": ("🇧🇸", "巴哈马"), "BB": ("🇧🇧", "巴巴多斯"),
}

CN_NAME_TO_CODE = {v[1]: k for k, v in COUNTRIES.items()}

EN_NAME_TO_CODE = {
    "hong kong": "HK", "taiwan": "TW", "macau": "MO", "macao": "MO", "japan": "JP", "korea": "KR",
    "singapore": "SG", "united states": "US", "usa": "US", "america": "US", "united kingdom": "GB",
    "england": "GB", "germany": "DE", "france": "FR", "netherlands": "NL", "holland": "NL",
    "canada": "CA", "australia": "AU", "russia": "RU", "turkey": "TR", "india": "IN", "brazil": "BR",
    "argentina": "AR", "vietnam": "VN", "thailand": "TH", "malaysia": "MY", "indonesia": "ID",
    "philippines": "PH", "mexico": "MX", "south africa": "ZA", "israel": "IL",
    "united arab emirates": "AE", "switzerland": "CH", "sweden": "SE", "finland": "FI", "norway": "NO",
    "poland": "PL", "spain": "ES", "italy": "IT", "austria": "AT", "belgium": "BE", "ireland": "IE",
    "portugal": "PT", "czech": "CZ", "ukraine": "UA", "kazakhstan": "KZ", "new zealand": "NZ",
    "romania": "RO", "hungary": "HU", "greece": "GR", "denmark": "DK", "estonia": "EE",
    "latvia": "LV", "lithuania": "LT", "bulgaria": "BG", "serbia": "RS", "croatia": "HR",
    "slovakia": "SK", "slovenia": "SI", "belarus": "BY", "georgia": "GE", "armenia": "AM",
    "azerbaijan": "AZ", "pakistan": "PK", "bangladesh": "BD", "sri lanka": "LK", "myanmar": "MM",
    "cambodia": "KH", "laos": "LA", "mongolia": "MN", "nepal": "NP", "saudi arabia": "SA",
    "egypt": "EG", "nigeria": "NG", "kenya": "KE", "chile": "CL", "colombia": "CO", "peru": "PE",
    "qatar": "QA", "kuwait": "KW", "oman": "OM", "jordan": "JO", "lebanon": "LB", "cyprus": "CY",
    "iceland": "IS", "luxembourg": "LU", "moldova": "MD", "uruguay": "UY", "costa rica": "CR",
    "panama": "PA", "china": "CN", "iran": "IR", "iraq": "IQ", "albania": "AL", "malta": "MT",
    "venezuela": "VE", "ecuador": "EC", "paraguay": "PY", "bolivia": "BO", "guam": "GU",
    "puerto rico": "PR", "brunei": "BN", "fiji": "FJ",
}

GROUP_PRIORITY = ["HK", "TW", "JP", "SG", "US", "KR", "GB", "DE", "NL", "FR", "CA", "AU"]
OTHER_GROUP = "🌍 其他"


def flag_code(name: str) -> str | None:
    s = name.lstrip()
    if len(s) >= 2 and all("\U0001F1E6" <= c <= "\U0001F1FF" for c in s[:2]):
        return "".join(chr(ord(c) - 0x1F1E6 + ord("A")) for c in s[:2])
    return None


def detect_country(name: str) -> str:
    code = flag_code(name)
    if code:
        return code
    m = re.match(r"^([A-Z]{2})(?:$|[\s\-_])", name.strip())
    if m and m.group(1) in COUNTRIES:
        return m.group(1)
    for zh, c in CN_NAME_TO_CODE.items():
        if zh in name:
            return c
    low = name.lower()
    for en, c in EN_NAME_TO_CODE.items():
        if en in low:
            return c
    return ""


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

    items = [(p, cc) for p, _, cc in seen.values()]
    if len(items) < 10:
        print("可用节点太少，放弃本次输出", file=sys.stderr)
        return 1

    def build_config(entries: list[tuple[dict, str]]) -> str:
        buckets: dict[str, list[str]] = {}
        for p, cc in entries:
            buckets.setdefault(cc, []).append(p["name"])

        known = [cc for cc in buckets if cc in COUNTRIES]
        ordered = sorted(
            known,
            key=lambda c: (
                GROUP_PRIORITY.index(c) if c in GROUP_PRIORITY else len(GROUP_PRIORITY),
                -len(buckets[c]),
                c,
            ),
        )
        if "" in buckets:
            ordered.append("")

        region_groups = []
        for cc in ordered:
            title = f"{COUNTRIES[cc][0]} {COUNTRIES[cc][1]}" if cc else OTHER_GROUP
            region_groups.append({"name": title, "type": "select", "proxies": buckets[cc]})

        all_names = [p["name"] for p, _ in entries]

        lines = [
            "mixed-port: 7890",
            "allow-lan: false",
            "mode: rule",
            "log-level: warning",
            "ipv6: false",
            "unified-delay: true",
            "tcp-concurrent: true",
            "proxies:",
        ]
        for p, _ in entries:
            lines.append("- " + json.dumps(p, ensure_ascii=False, separators=(", ", ": "), default=str))
        lines.append("proxy-groups:")
        lines.append("- " + json.dumps(
            {"name": "PROXY", "type": "select",
             "proxies": ["AUTO", *[g["name"] for g in region_groups], "DIRECT"]},
            ensure_ascii=False))
        lines.append("- " + json.dumps(
            {
                "name": "AUTO",
                "type": "url-test",
                "url": "http://www.gstatic.com/generate_204",
                "interval": 300,
                "tolerance": 50,
                "proxies": all_names,
            },
            ensure_ascii=False))
        for g in region_groups:
            lines.append("- " + json.dumps(g, ensure_ascii=False))
        lines.extend([
            "rules:",
            "- GEOSITE,private,DIRECT",
            "- GEOIP,private,DIRECT,no-resolve",
            "- GEOSITE,cn,DIRECT",
            "- GEOIP,CN,DIRECT",
            "- MATCH,PROXY",
        ])
        return "\n".join(lines) + "\n"

    def write(path: Path, entries: list[tuple[dict, str]]) -> None:
        content = build_config(entries)
        check = yaml.safe_load(content)  # 自检必须能解析
        assert isinstance(check, dict) and len(check["proxies"]) == len(entries)
        groups = check["proxy-groups"]
        assert groups[0]["name"] == "PROXY" and groups[1]["name"] == "AUTO"
        path.write_text(content, encoding="utf-8", newline="\n")
        print(f"{path.name}: {len(entries)} 个节点, {len(groups) - 2} 个国家/地区组, "
              f"{len(content.encode('utf-8')) / 1024:.0f} KB")

    write(OUTPUT_DIR / "clash.yaml", items)
    lite = [(p, cc) for p, label, cc in seen.values() if not label.startswith(LITE_EXCLUDED_PREFIX)]
    write(OUTPUT_DIR / "clash-lite.yaml", lite)

    unknown = sum(1 for _, cc in items if not cc)
    print("各来源新增:", ", ".join(f"{k}={v}" for k, v in stats))
    print(f"未识别国家节点: {unknown}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
