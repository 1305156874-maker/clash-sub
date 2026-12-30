"""基础常量与国家/地区识别工具。"""
from __future__ import annotations

import os
import re

from countries_dict import COUNTRY_NAMES
from sources_meta import (
    AU1RXX_BASE, AU1RXX_COUNTRIES, EN_NAME_TO_CODE, LITE_EXCLUDED_PREFIX, SOURCES,
)

UA = "Mozilla/5.0 (compatible; clash-sub-mirror/1.0)"


def _env_int(name: str, default: int, minimum: int = 1) -> int:
    """读取整数环境变量；非法值回退默认值，避免一次手滑把配置写坏。"""
    try:
        return max(minimum, int(os.environ.get(name, "").strip() or default))
    except (TypeError, ValueError):
        return default


# AUTO 只保留按探测延迟排序的 Top N；住宅宽带同样限量，避免策略组过大导致循环测速压力
AUTO_MAX_NODES = _env_int("AUTO_MAX_NODES", 100)
RESIDENTIAL_MAX_NODES = _env_int("RESIDENTIAL_MAX_NODES", 50)
AUTO_TEST_INTERVAL = _env_int("AUTO_TEST_INTERVAL", 300, 30)
# 超过该探测耗时的已验证节点直接丢弃，不写入订阅
MAX_NODE_LATENCY = _env_int("MAX_NODE_LATENCY", 5000)


def flag_for_code(cc: str) -> str:
    if len(cc) == 2 and cc.isalpha() and cc.isupper():
        return "".join(chr(0x1F1E6 + ord(ch) - ord("A")) for ch in cc)
    return chr(0x1F3F3) + chr(0xFE0F)


COUNTRIES = {cc: (flag_for_code(cc), zh) for cc, zh in COUNTRY_NAMES.items()}
CN_NAME_TO_CODE = {v[1]: k for k, v in COUNTRIES.items()}


def country_meta(cc: str) -> tuple[str, str]:
    """返回 (国旗, 中文名)；字典里没有的 ISO 代码兜底用对应区域旗帜 + 代码。"""
    if cc not in COUNTRIES:
        flag = flag_for_code(cc) if len(cc) == 2 else chr(0x1F3F3) + chr(0xFE0F)
        COUNTRIES[cc] = (flag, cc)
    return COUNTRIES[cc]


GROUP_PRIORITY = ["HK", "TW", "JP", "SG", "US", "KR", "GB", "DE", "NL", "FR", "CA", "AU"]


OTHER_GROUP = chr(0x1F30D) + " 其他"


def flag_code(name: str) -> str | None:
    s = name.lstrip()
    if len(s) >= 2 and all(0x1F1E6 <= ord(c) <= 0x1F1FF for c in s[:2]):
        return "".join(chr(ord(c) - 0x1F1E6 + ord("A")) for c in s[:2])
    return None


def detect_country(name: str) -> str:
    code = flag_code(name)
    if code:
        return code
    m = re.match(r"^([A-Z]{2})(?:$|[ ]|[-_])", name.strip())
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
