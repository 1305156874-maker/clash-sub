"""生成并自检 Clash 配置文本。"""
from __future__ import annotations

import json
from pathlib import Path

import yaml

from cfg_meta import GROUP_PRIORITY, OTHER_GROUP, country_meta
from ip_info import UNVERIFIED_GROUP

def build_config(entries_cc, auto_names_ordered, probing: bool) -> str:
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

    all_verified = [n for names in buckets.values() for n in names]
    name_set = set(all_verified)
    auto_names = [n for n in auto_names_ordered if n in name_set]
    if len(auto_names) < 10 and all_verified:
        auto_names = all_verified  # 兜底避免空 AUTO

    # 单独抽出已验证的住宅宽带节点（按热门国家优先排序，便于查看）
    res_buckets: dict[str, list[str]] = {}
    for p, cc, ok in entries_cc:
        if ok and "·住宅" in p["name"]:
            res_buckets.setdefault(cc, []).append(p["name"])
    res_names = [n for cc in sorted(res_buckets) for n in res_buckets[cc]]

    top_options = ["AUTO"]
    if res_names:
        top_options.append("住宅宽带")
    top_options += [g["name"] for g in region_groups] + ["DIRECT"]

    test_params = {
        "type": "url-test",
        # 与 FlClash 默认测速地址保持一致（HTTPS 204），减少 http/https 两套延迟缓存不一致
        "url": "https://www.gstatic.com/generate_204",
        "interval": 180,
        "tolerance": 80,
        "lazy": True,
    }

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
        {"name": "PROXY", "type": "select", "proxies": top_options},
        ensure_ascii=False))
    lines.append("- " + json.dumps(
        {"name": "AUTO", **test_params, "proxies": auto_names},
        ensure_ascii=False))
    if res_names:
        lines.append("- " + json.dumps(
            {"name": "住宅宽带", **test_params, "proxies": res_names},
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


def write_config(path: Path, entries_cc, auto_names_ordered, probing: bool) -> None:
    content = build_config(entries_cc, auto_names_ordered, probing)
    check = yaml.safe_load(content)  # 自检必须能解析
    assert isinstance(check, dict) and len(check["proxies"]) == len(entries_cc)
    groups = check["proxy-groups"]
    assert groups[0]["name"] == "PROXY" and groups[1]["name"] == "AUTO"
    names_in_doc = {p["name"] for p in check["proxies"]}
    res_groups = [g for g in groups if g["name"] == "住宅宽带"]
    if res_groups:
        assert set(res_groups[0]["proxies"]) <= names_in_doc
        assert "住宅宽带" in groups[0]["proxies"]
    group_names = {g["name"] for g in groups}
    for g in groups:
        assert all(n in names_in_doc or n in group_names or n in ("DIRECT", "REJECT") for n in g["proxies"]), \
            f"{g['name']} 引用了不存在的节点"
    path.write_text(content, encoding="utf-8", newline="\n")
    print(f"{path.name}: {len(entries_cc)} 个节点, {len(groups) - 2 - len(res_groups)} 个国家/地区组, "
          f"{len(content.encode('utf-8')) / 1024:.0f} KB")
