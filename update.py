#!/usr/bin/env python3
"""聚合多个公开免费 Clash 订阅 -> 去重、清洗、探测真实出站国家、按真实国家分组 -> 输出 clash.yaml。

只在 GitHub Actions 里跑，也可以本地 `python update.py` 手动生成一次。
"""
from __future__ import annotations

import concurrent.futures
import json
import os
import re
import socket
import subprocess
import sys
import tempfile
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


MIHOMO_BIN = os.environ.get("MIHOMO_BIN", "/tmp/mihomo")
PROBE_BASE_PORT = int(os.environ.get("PROBE_BASE_PORT", "21000"))
PROBE_WORKERS = int(os.environ.get("PROBE_WORKERS", "64"))
PROBE_TIMEOUT = 7
UNVERIFIED_GROUP = "❓ 未验证"


def country_meta(cc: str) -> tuple[str, str]:
    """返回 (国旗, 中文名)；字典里没有的 ISO 代码兜底用通用旗帜 + 代码。"""
    if cc not in COUNTRIES:
        if len(cc) == 2 and cc.isalpha() and cc.isupper():
            flag = "".join(chr(0x1F1E6 + ord(ch) - ord("A")) for ch in cc)
        else:
            flag = "🏳️"
        COUNTRIES[cc] = (flag, cc)
    return COUNTRIES[cc]


_CN_NAMES_SORTED = sorted(CN_NAME_TO_CODE, key=len, reverse=True)


def rebuild_name(name: str, cc: str) -> str:
    """按真实出站国家重写节点名前缀：去掉旧的国旗/国家名/国家代码，换成真实国家的国旗 + 中文名。"""
    flag, cn = country_meta(cc)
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
    rest = rest.strip(" |-_/·")
    if not rest:
        rest = name
    return f"{flag} {cn} | {rest}"[:64]


def _probe_one(port: int) -> tuple[str | None, str | None]:
    opener = urllib.request.build_opener(
        urllib.request.ProxyHandler({"http": f"http://127.0.0.1:{port}", "https": f"http://127.0.0.1:{port}"})
    )
    try:
        with opener.open("https://www.cloudflare.com/cdn-cgi/trace", timeout=PROBE_TIMEOUT) as resp:
            body = resp.read().decode("utf-8", "replace")
        info = dict(line.split("=", 1) for line in body.splitlines() if "=" in line)
        loc = (info.get("loc") or "").strip().upper()
        if len(loc) == 2 and loc.isalpha():
            return info.get("ip"), loc
    except Exception:  # noqa: BLE001
        pass
    try:  # 备选：ip-api.com（仅 http，按出口 IP 限速，够用）
        with opener.open("http://ip-api.com/json/?fields=status,countryCode,query", timeout=PROBE_TIMEOUT) as resp:
            data = json.loads(resp.read().decode("utf-8", "replace"))
        if data.get("status") == "success":
            loc = (data.get("countryCode") or "").strip().upper()
            if len(loc) == 2 and loc.isalpha():
                return data.get("query"), loc
    except Exception:  # noqa: BLE001
        pass
    return None, None


def probe_exits(proxies: list[dict]) -> dict[str, tuple[str | None, str | None]]:
    """起一个临时 mihomo，每个节点开一个本地 mixed 监听端口，并发访问 Cloudflare trace 拿真实出口 IP/国家。"""
    if not (os.path.isfile(MIHOMO_BIN) and os.access(MIHOMO_BIN, os.X_OK)):
        print("  ! 未找到 mihomo 内核，跳过出站探测（退回按节点名分组）")
        return {}
    workdir = Path(tempfile.mkdtemp(prefix="probe-"))
    cfg_lines = ["mixed-port: 17890", "log-level: silent", "proxies:"]
    for p in proxies:
        cfg_lines.append("- " + json.dumps(p, ensure_ascii=False, separators=(", ", ": "), default=str))
    cfg_lines.append("listeners:")
    for i, p in enumerate(proxies):
        cfg_lines.append("- " + json.dumps(
            {"name": f"probe-{i}", "type": "mixed", "port": PROBE_BASE_PORT + i, "listen": "127.0.0.1", "proxy": p["name"]},
            ensure_ascii=False))
    cfg_lines.append("rules:")
    cfg_lines.append("- MATCH,DIRECT")
    cfg = workdir / "probe.yaml"
    cfg.write_text("\n".join(cfg_lines) + "\n", encoding="utf-8")

    proc = None
    try:
        proc = subprocess.Popen(
            [MIHOMO_BIN, "-d", str(workdir), "-f", str(cfg)],
            stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
        # 等内核把监听端口开起来
        ready = False
        for _ in range(30):
            if proc.poll() is not None:
                break
            try:
                with socket.create_connection(("127.0.0.1", PROBE_BASE_PORT), timeout=0.5):
                    ready = True
                    break
            except OSError:
                time.sleep(0.5)
        if not ready:
            print("  ! mihomo 启动失败，跳过出站探测")
            return {}

        t0 = time.time()
        results: dict[str, tuple[str | None, str | None]] = {}
        with concurrent.futures.ThreadPoolExecutor(max_workers=PROBE_WORKERS) as pool:
            futures = {pool.submit(_probe_one, PROBE_BASE_PORT + i): p["name"] for i, p in enumerate(proxies)}
            for fut in concurrent.futures.as_completed(futures):
                name = futures[fut]
                try:
                    results[name] = fut.result()
                except Exception:  # noqa: BLE001
                    results[name] = (None, None)
        ok = sum(1 for r in results.values() if r[1])
        print(f"  出站探测完成：{ok}/{len(proxies)} 个节点可用，耗时 {time.time() - t0:.0f}s")
        return results
    finally:
        if proc is not None:
            proc.terminate()
            try:
                proc.wait(timeout=5)
            except Exception:  # noqa: BLE001
                proc.kill()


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

    # 出站实测：真实出口 IP / 国家
    probe = probe_exits([p for p, _ in entries])
    probing = bool(probe)

    verified_entries: list[tuple[dict, str, bool]] = []
    renamed = 0
    unverified = 0
    for p, name_cc in entries:
        r = probe.get(p["name"]) if probing else None
        if r and r[1]:
            cc = r[1]
            if cc != detect_country(p["name"]):
                p["name"] = rebuild_name(p["name"], cc)
                renamed += 1
            verified_entries.append((p, cc, True))
        elif probing:
            verified_entries.append((p, "", False))
            unverified += 1
        else:
            verified_entries.append((p, name_cc, True))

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

    def build_config(entries_cc: list[tuple[dict, str, bool]]) -> str:
        buckets: dict[str, list[str]] = {}
        unverified_names: list[str] = []
        for p, cc, ok in entries_cc:
            if not ok:
                unverified_names.append(p["name"])
            else:
                buckets.setdefault(cc, []).append(p["name"])

        known = [cc for cc in buckets if cc]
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
            if cc:
                flag, cn = country_meta(cc)
                title = f"{flag} {cn}"
            else:
                title = OTHER_GROUP
            region_groups.append({"name": title, "type": "select", "proxies": buckets[cc]})

        if unverified_names:
            region_groups.append({"name": UNVERIFIED_GROUP, "type": "select", "proxies": unverified_names})

        verified_names = [n for names in buckets.values() for n in names]
        auto_names = verified_names if probing else [p["name"] for p, _, _ in entries_cc]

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
        for p, _, _ in entries_cc:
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
                "proxies": auto_names,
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

    def write(path: Path, entries_cc: list[tuple[dict, str, bool]]) -> None:
        content = build_config(entries_cc)
        check = yaml.safe_load(content)  # 自检必须能解析
        assert isinstance(check, dict) and len(check["proxies"]) == len(entries_cc)
        groups = check["proxy-groups"]
        assert groups[0]["name"] == "PROXY" and groups[1]["name"] == "AUTO"
        path.write_text(content, encoding="utf-8", newline="\n")
        print(f"{path.name}: {len(entries_cc)} 个节点, {len(groups) - 2} 个国家/地区组, "
              f"{len(content.encode('utf-8')) / 1024:.0f} KB")

    write(OUTPUT_DIR / "clash.yaml", verified_entries)
    lite = [(p, cc, ok) for (p, cc, ok), (_, label, _) in zip(verified_entries, seen.values())
            if not label.startswith(LITE_EXCLUDED_PREFIX)]
    write(OUTPUT_DIR / "clash-lite.yaml", lite)

    print("各来源新增:", ", ".join(f"{k}={v}" for k, v in stats))
    print(f"出站实测：已验证 {len(verified_entries) - unverified} 个，未验证 {unverified} 个，修正国家图标 {renamed} 个")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
