#!/usr/bin/env python3
"""聚合多个公开免费 Clash 订阅 -> 去重、清洗 -> 输出 clash.yaml。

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
    ("Au1rxx", "https://raw.githubusercontent.com/Au1rxx/free-vpn-subscriptions/main/output/clash.yaml"),
]

OUTPUT_DIR = Path(__file__).resolve().parent
LITE_EXCLUDED = {"Au1rxx"}  # 超大规模来源，从精简版中排除
UA = "Mozilla/5.0 (compatible; clash-sub-mirror/1.0)"


def fetch(url: str) -> str | None:
    for attempt in range(2):
        try:
            req = urllib.request.Request(url, headers={"User-Agent": UA, "Accept": "*/*"})
            with urllib.request.urlopen(req, timeout=45) as resp:
                data = resp.read()
            if len(data) < 50:
                print(f"  ! 空响应({len(data)}B): {url}")
                return None
            text = data.decode("utf-8-sig", errors="replace")
            return text
        except Exception as err:  # noqa: BLE001
            print(f"  ! 抓取失败(第{attempt + 1}次) {url}: {err}")
            time.sleep(3)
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
    # 去掉 None / 空字符串字段
    return {k: v for k, v in p.items() if v is not None and v != ""}


def main() -> int:
    seen: dict[str, tuple[dict, str]] = {}
    names: set[str] = set()
    stats: list[tuple[str, int]] = []

    for label, url in SOURCES:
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

        ref = list(proxies)
        added = 0
        for item in ref:
            p = clean_proxy(item)
            if not p:
                continue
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
            seen[key] = (p, label)
            added += 1
        stats.append((label, added))
        print(f"  -> 读入 {len(proxies)}，新增 {added}，累计 {len(seen)}")

    proxies = [p for p, _ in seen.values()]
    if len(proxies) < 10:
        print("可用节点太少，放弃本次输出", file=sys.stderr)
        return 1

    def build_config(items: list[dict]) -> str:
        names = [p["name"] for p in items]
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
        for p in items:
            lines.append("- " + json.dumps(p, ensure_ascii=False, separators=(", ", ": "), default=str))
        lines.append("proxy-groups:")
        lines.append("- " + json.dumps(
            {"name": "PROXY", "type": "select", "proxies": ["AUTO", "DIRECT", *names]},
            ensure_ascii=False))
        lines.append("- " + json.dumps(
            {
                "name": "AUTO",
                "type": "url-test",
                "url": "http://www.gstatic.com/generate_204",
                "interval": 300,
                "tolerance": 50,
                "proxies": names,
            },
            ensure_ascii=False))
        lines.extend([
            "rules:",
            "- GEOSITE,private,DIRECT",
            "- GEOIP,private,DIRECT,no-resolve",
            "- GEOSITE,cn,DIRECT",
            "- GEOIP,CN,DIRECT",
            "- MATCH,PROXY",
        ])
        return "\n".join(lines) + "\n"

    def write(path: Path, items: list[dict]) -> None:
        content = build_config(items)
        check = yaml.safe_load(content)  # 自检必须能解析
        assert isinstance(check, dict) and len(check["proxies"]) == len(items)
        path.write_text(content, encoding="utf-8", newline="\n")
        print(f"{path.name}: {len(items)} 个节点, {len(content.encode('utf-8')) / 1024:.0f} KB")

    write(OUTPUT_DIR / "clash.yaml", proxies)
    lite = [p for p, src_label in seen.values() if src_label not in LITE_EXCLUDED]
    write(OUTPUT_DIR / "clash-lite.yaml", lite)

    print("各来源新增:", ", ".join(f"{k}={v}" for k, v in stats))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
