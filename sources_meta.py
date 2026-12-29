"""订阅源与英文国家名常量。"""

SOURCES = [
    # (名字, 订阅地址)
    ("Free-Nodes", "https://735754647.github.io/Free-Nodes/clash.yaml"),
    ("proxypool", "https://raw.githubusercontent.com/snakem982/proxypool/main/source/clash-meta-2.yaml"),
    ("shaoyouvip", "https://raw.githubusercontent.com/shaoyouvip/free/main/mihomo.yaml"),
    ("zhuhaiuk", "https://raw.githubusercontent.com/zhuhaiuk/free-nodes/main/clash_config.yaml"),
    ("haiwanai", "https://raw.githubusercontent.com/haiwanai/free-nodes/main/sub.yaml"),
    ("ermaozi", "https://raw.githubusercontent.com/ermaozi01/free_clash_vpn/main/subscribe/clash.yml"),
    ("FreeHarbor", "https://raw.githubusercontent.com/Leechuihui/FreeHarbor/main/clients/clash.yaml"),
    ("jifeng250", "https://raw.githubusercontent.com/jifeng250/free-nodes/main/clash.yaml"),
    ("Agumuzi", "https://raw.githubusercontent.com/Agumuzi/crhopper/main/CR-Hopper.yaml"),
    ("looomix", "https://raw.githubusercontent.com/looomix/Node-Configs/main/configs/clash/config.yaml"),
]


AU1RXX_BASE = "https://raw.githubusercontent.com/Au1rxx/free-vpn-subscriptions/main/output/by-country/clash-{}.yaml"


AU1RXX_COUNTRIES = [
    "AU", "BE", "CA", "CH", "CO", "DE", "FR", "GB", "HK", "ID", "IT",
    "JP", "KR", "MX", "MY", "NL", "NZ", "SG", "TH", "TW", "US",
]


LITE_EXCLUDED_PREFIX = "Au1rxx"  # 超大规模来源，从精简版中排除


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
