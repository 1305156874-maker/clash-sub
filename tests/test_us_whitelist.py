"""美国节点白名单：非白名单美国已验证节点被移除，其他国家和未验证节点保留。"""
from __future__ import annotations

import json
import sys
import unittest
from pathlib import Path
from unittest import mock

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

import update  # noqa: E402


def make_proxy(name, server):
    return {"name": name, "type": "ss", "server": server, "port": 443,
            "cipher": "aes-128-gcm", "password": "pw"}


class UsWhitelistTests(unittest.TestCase):
    def test_keeps_only_whitelisted_us_nodes(self):
        proxies = [make_proxy(f"Node-{i:02d}", f"node{i}.example") for i in range(12)]
        source = "proxies:\n" + "\n".join(
            "- " + json.dumps(p, ensure_ascii=False) for p in proxies) + "\n"
        results = {}
        for i, p in enumerate(proxies):
            cc = "JP" if i == 11 else "US"
            results[p["name"]] = (f"10.0.0.{i}", cc, 500, True)
        captured = []

        def fake_write(path, entries_cc, auto_names, probing):
            captured.append([p["name"] for p, _, _ in entries_cc])

        keep = {"Node-02", "Node-03", "Node-11"}
        with mock.patch.object(update, "source_entries", return_value=[("test", "http://invalid", None)]), \
             mock.patch.object(update, "fetch", return_value=source), \
             mock.patch.object(update, "probe_exits", return_value=results), \
             mock.patch.object(update, "classify_exit_ips", return_value={}), \
             mock.patch.object(update, "write_config", side_effect=fake_write), \
             mock.patch.object(update, "load_us_whitelist", return_value=keep):
            rc = update.main()
        self.assertEqual(rc, 0)
        names = [n.rsplit("| ", 1)[-1].strip() for n in captured[0]]
        self.assertEqual(sorted(names), ["Node-02", "Node-03", "Node-11"])


if __name__ == "__main__":
    unittest.main()
