"""核心回归测试：去重、命名、策略组规模与 skip-cert-verify 行为。"""
from __future__ import annotations

import json
import sys
import unittest
from pathlib import Path
from unittest import mock

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

import yaml  # noqa: E402

import cfg_meta  # noqa: E402
import render  # noqa: E402
import update  # noqa: E402
from ip_info import rebuild_name  # noqa: E402
from ip_lookup import classify_ip_type  # noqa: E402


def make_proxy(name, server="example.com", **extra):
    proxy = {"name": name, "type": "ss", "server": server, "port": 443,
             "cipher": "aes-128-gcm", "password": "pw"}
    proxy.update(extra)
    return proxy


class CleanProxyTests(unittest.TestCase):
    def test_sanitizes_and_validates(self):
        p = update.clean_proxy({
            "name": "  A\x00 B  ", "type": " VMESS ", "server": " example.com ", "port": "443",
            "skip-cert-verify": False,
        })
        self.assertEqual(p["name"], "A B")
        self.assertEqual(p["type"], "vmess")
        self.assertEqual(p["server"], "example.com")
        self.assertEqual(p["port"], 443)
        self.assertIs(p["skip-cert-verify"], False)
        self.assertNotIn("skip-cert-verify", update.clean_proxy(make_proxy("ok")))

    def test_rejects_invalid(self):
        bad = [
            None, "x",
            {"name": "x", "type": "ss", "server": "s", "port": 0},
            {"name": "x", "type": "ss", "server": "s", "port": True},
            {"name": "x", "type": "ss", "server": "s", "port": 70000},
            {"name": "", "type": "ss", "server": "s", "port": 443},
            {"name": "x", "type": "", "server": "s", "port": 443},
            {"name": "x", "type": "ss", "server": "", "port": 443},
        ]
        for item in bad:
            self.assertIsNone(update.clean_proxy(item), item)

    def test_normalizes_skip_cert_verify_aliases(self):
        p = update.clean_proxy(make_proxy("alias", skipCertVerify=True))
        self.assertIs(p["skip-cert-verify"], True)
        self.assertNotIn("skipCertVerify", p)

        p = update.clean_proxy(make_proxy("alias2", skip_cert_verify=False))
        self.assertIs(p["skip-cert-verify"], False)
        self.assertNotIn("skip_cert_verify", p)

        p = update.clean_proxy(make_proxy(
            "both", **{"skip-cert-verify": False, "skipCertVerify": True}))
        self.assertIs(p["skip-cert-verify"], False)
        self.assertNotIn("skipCertVerify", p)

    def test_defaults_client_fingerprint_for_reality(self):
        reality = {"public-key": "k", "short-id": "s"}
        p = update.clean_proxy(make_proxy("r1", type="vless", **{"reality-opts": reality}))
        self.assertEqual(p["client-fingerprint"], "chrome")

        p = update.clean_proxy(make_proxy(
            "r2", type="vless", **{"reality-opts": reality, "client-fingerprint": "firefox"}))
        self.assertEqual(p["client-fingerprint"], "firefox")

        self.assertNotIn("client-fingerprint", update.clean_proxy(make_proxy("plain")))


class DedupTests(unittest.TestCase):
    def test_canon_key_groups_same_endpoint_and_protocol(self):
        a = {"name": "a", "type": "vmess", "server": "s", "port": 443, "uuid": "u",
             "skip-cert-verify": False, "udp": True, "sni": "Example.com", "network": "tcp",
             "cipher": "aes-128-gcm"}
        b = {"name": "b", "type": "vmess", "server": "S", "port": 443, "uuid": "other",
             "servername": "example.org", "network": "ws", "cipher": "auto"}
        self.assertEqual(update.canon_key(a), update.canon_key(b))
        # 端口、协议、服务器任一不同都不合并
        self.assertNotEqual(update.canon_key(a), update.canon_key(dict(a, port=8443)))
        self.assertNotEqual(update.canon_key(a), update.canon_key(dict(a, type="vless")))
        self.assertNotEqual(update.canon_key(a), update.canon_key(dict(a, server="t")))

    def test_canon_key_normalizes_hysteria2_auth(self):
        a = {"name": "a", "type": "hysteria2", "server": "s", "port": 443, "auth-str": "pw"}
        b = {"name": "b", "type": "hysteria2", "server": "s", "port": 443, "password": "pw"}
        self.assertEqual(update.canon_key(a), update.canon_key(b))


class NamingTests(unittest.TestCase):
    def test_rebuild_name_replaces_prefix_and_limits_length(self):
        n = rebuild_name("\U0001F1FA\U0001F1F8 美国·机房 | old", "JP", "住宅")
        self.assertTrue(n.startswith("\U0001F1EF\U0001F1F5 日本·住宅 | "))
        self.assertIn("old", n)
        self.assertNotIn("美国", n)
        long_name = rebuild_name("x" * 200, "US", "机房")
        self.assertLessEqual(len(long_name), 64)

    def test_detect_country(self):
        self.assertEqual(cfg_meta.detect_country("\U0001F1EF\U0001F1F5 日本 | x"), "JP")
        self.assertEqual(cfg_meta.detect_country("US Node"), "US")
        self.assertEqual(cfg_meta.detect_country("高速德国节点"), "DE")
        self.assertEqual(cfg_meta.detect_country("Tokyo Japan"), "JP")
        self.assertEqual(cfg_meta.detect_country("whatever"), "")

    def test_classify_ip_type(self):
        self.assertEqual(classify_ip_type("hosting", "Example"), "机房")
        self.assertEqual(classify_ip_type("isp", "China Mobile"), "移动")
        self.assertEqual(classify_ip_type("isp", "Comcast"), "住宅")
        self.assertEqual(classify_ip_type("business", "Some Corp"), "商宽")
        self.assertEqual(classify_ip_type("", "unknown"), "")
        self.assertEqual(classify_ip_type("", "unknown", hosting_flag=False, mobile_flag=False), "住宅")


class AutoPickTests(unittest.TestCase):
    @staticmethod
    def entries():
        def e(name, latency, eligible=True, ok=True):
            return {"proxy": {"name": name}, "ok": ok, "latency": latency, "auto_eligible": eligible}
        return [
            e("slow-ok", 3500), e("fast-ok", 100), e("mid-ok", 900),
            e("too-slow", 4100, eligible=False), e("failed", None, eligible=False, ok=False),
            e("fastest-but-ineligible", 10, eligible=False),
        ]

    def test_picks_fastest_eligible_up_to_limit(self):
        names = update._pick_auto_names(self.entries(), 2)
        self.assertEqual(names, ["fast-ok", "mid-ok"])

    def test_fallback_stays_limited_when_no_eligible(self):
        items = [
            {"proxy": {"name": "b"}, "ok": True, "latency": 500, "auto_eligible": False},
            {"proxy": {"name": "a"}, "ok": True, "latency": 100, "auto_eligible": False},
            {"proxy": {"name": "c"}, "ok": True, "latency": 300, "auto_eligible": False},
        ]
        self.assertEqual(update._pick_auto_names(items, 2), ["a", "c"])

    def test_fallback_to_unverified_when_nothing_verified(self):
        items = [
            {"proxy": {"name": n}, "ok": False, "latency": None, "auto_eligible": False}
            for n in ("b", "a", "c")
        ]
        self.assertEqual(update._pick_auto_names(items, 2), ["a", "b"])


class RenderTests(unittest.TestCase):
    def build_entries(self, n_auto=140, n_res=70, n_unverified=3):
        entries = []
        for i in range(n_auto):
            entries.append((make_proxy(f"\U0001F1FA\U0001F1F8 美国·机房 | auto-{i:03d}", f"a{i}.example"), "US", True))
        for i in range(n_res):
            entries.append((make_proxy(f"\U0001F1EF\U0001F1F5 日本·住宅 | res-{i:03d}", f"r{i}.example"), "JP", True))
        for i in range(n_unverified):
            entries.append((make_proxy(f"unknown-{i}", f"u{i}.example"), "", False))
        return entries

    def test_auto_and_residential_are_bounded(self):
        entries = self.build_entries()
        requested = [p["name"] for p, _, ok in entries if ok]  # 故意传全部已验证节点
        doc = yaml.safe_load(render.build_config(entries, requested, True))
        groups = {g["name"]: g for g in doc["proxy-groups"]}
        auto = groups["AUTO"]
        res = groups["住宅宽带"]
        self.assertEqual(len(auto["proxies"]), min(len(requested), cfg_meta.AUTO_MAX_NODES))
        self.assertLessEqual(len(auto["proxies"]), cfg_meta.AUTO_MAX_NODES)
        self.assertEqual(auto["proxies"], requested[:len(auto["proxies"])])
        self.assertEqual(auto["interval"], cfg_meta.AUTO_TEST_INTERVAL)
        self.assertEqual(auto["timeout"], 5000)
        self.assertEqual(len(res["proxies"]), min(70, cfg_meta.RESIDENTIAL_MAX_NODES))
        res_names = [p["name"] for p, _, ok in entries if ok and "·住宅" in p["name"]]
        self.assertEqual(res["proxies"], res_names[:len(res["proxies"])])
        self.assertEqual(groups["PROXY"]["proxies"][:2], ["AUTO", "住宅宽带"])
        self.assertIn("❓ 未验证", groups["PROXY"]["proxies"])
        self.assertEqual(len(groups["❓ 未验证"]["proxies"]), 3)

    def test_auto_filters_unknown_and_unverified_names(self):
        entries = self.build_entries(n_auto=5, n_res=2, n_unverified=2)
        verified = [p["name"] for p, _, ok in entries if ok]
        unverified = [p["name"] for p, _, ok in entries if not ok]
        doc = yaml.safe_load(render.build_config(entries, ["ghost", unverified[0], verified[2], verified[0]], True))
        auto = next(g for g in doc["proxy-groups"] if g["name"] == "AUTO")
        self.assertEqual(auto["proxies"], [verified[2], verified[0]])

    def test_auto_fallback_is_bounded_when_no_candidates(self):
        entries = self.build_entries(n_auto=140, n_res=0, n_unverified=0)
        doc = yaml.safe_load(render.build_config(entries, [], True))
        auto = next(g for g in doc["proxy-groups"] if g["name"] == "AUTO")
        self.assertEqual(auto["proxies"], [p["name"] for p, _, _ in entries[:cfg_meta.AUTO_MAX_NODES]])

    def test_auto_nonempty_when_only_unverified(self):
        entries = [(make_proxy("unknown-0", "u0.example"), "", False)]
        doc = yaml.safe_load(render.build_config(entries, [], True))
        auto = next(g for g in doc["proxy-groups"] if g["name"] == "AUTO")
        self.assertEqual(auto["proxies"], ["unknown-0"])

    def test_residential_detection_ignores_rest_of_name(self):
        entries = [
            (make_proxy("\U0001F1FA\U0001F1F8 美国·机房 | 套餐·住宅线路", "a.example"), "US", True),
            (make_proxy("\U0001F1EF\U0001F1F5 日本·住宅 | res", "b.example"), "JP", True),
        ]
        doc = yaml.safe_load(render.build_config(entries, [entries[0][0]["name"]], True))
        res = next(g for g in doc["proxy-groups"] if g["name"] == "住宅宽带")
        self.assertEqual(res["proxies"], ["\U0001F1EF\U0001F1F5 日本·住宅 | res"])


class EndToEndMainTests(unittest.TestCase):
    def test_main_keeps_original_skip_cert_verify_and_limits_auto(self):
        n = 12
        proxies = []
        for i in range(n):
            p = make_proxy(f"Node-{i:02d}", f"node{i}.example")
            if i == 0:
                p["skip-cert-verify"] = False
            if i == 1:
                p["skip-cert-verify"] = True
            proxies.append(p)
        source_text = "proxies:\n" + "\n".join("- " + json.dumps(p, ensure_ascii=False) for p in proxies) + "\n"

        # 10 个达标候选、1 个 gstatic 失败、1 个 trace 失败；Node-11 延迟最低
        probe_results = {}
        for i, p in enumerate(proxies):
            if i == 0:
                probe_results[p["name"]] = (f"10.0.0.{i}", "US", 300, False)
            elif i == 1:
                probe_results[p["name"]] = (None, None, 0, False)
            else:
                probe_results[p["name"]] = (f"10.0.0.{i}", "US", 1000 - i * 30, True)

        captured = []

        def fake_write(path, entries_cc, auto_names, probing):
            captured.append({"path": Path(path).name, "entries": entries_cc,
                             "auto": list(auto_names), "probing": probing})

        with mock.patch.object(update, "source_entries", return_value=[("test", "http://invalid", None)]), \
             mock.patch.object(update, "fetch", return_value=source_text), \
             mock.patch.object(update, "probe_exits", return_value=probe_results), \
             mock.patch.object(update, "classify_exit_ips", return_value={}), \
             mock.patch.object(update, "write_config", side_effect=fake_write), \
             mock.patch.object(update, "AUTO_MAX_NODES", 3), \
             mock.patch.object(update, "load_us_whitelist", return_value=None):
            rc = update.main()
        self.assertEqual(rc, 0)
        self.assertEqual([c["path"] for c in captured], ["clash.yaml", "clash-lite.yaml"])

        full = captured[0]
        self.assertTrue(full["probing"])
        entries = full["entries"]
        by_suffix = {}
        for p, cc, ok in entries:
            key = p["name"].rsplit("| ", 1)[-1].strip()
            by_suffix[key] = p
        self.assertNotIn("skip-cert-verify", by_suffix["Node-02"])
        self.assertIs(by_suffix["Node-00"].get("skip-cert-verify"), False)
        self.assertIs(by_suffix["Node-01"].get("skip-cert-verify"), True)
        self.assertEqual(len(full["auto"]), 3)
        self.assertTrue(full["auto"][0].endswith("Node-11"))
        self.assertTrue(full["auto"][1].endswith("Node-10"))
        self.assertTrue(full["auto"][2].endswith("Node-09"))
        # 未验证节点不进入 AUTO
        self.assertFalse(any("Node-01" in name for name in full["auto"]))
        # 已验证节点按延迟排序：Node-11 在最前，未验证排在最后
        ordered_names = [p["name"] for p, _, ok in entries]
        self.assertTrue(ordered_names[0].endswith("Node-11"))
        self.assertFalse(entries[-1][2])
        self.assertEqual(entries[0][1], "US")


if __name__ == "__main__":
    unittest.main()
