"""延迟过滤：实测耗时超过 MAX_NODE_LATENCY 的节点不写入订阅。"""
from __future__ import annotations

import json
import sys
import unittest
from pathlib import Path
from unittest import mock

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

import cfg_meta  # noqa: E402
import update  # noqa: E402


def make_proxy(name, server):
    return {"name": name, "type": "ss", "server": server, "port": 443,
            "cipher": "aes-128-gcm", "password": "pw"}


class LatencyFilterTests(unittest.TestCase):
    def test_drops_verified_nodes_slower_than_limit(self):
        n = 12
        proxies = [make_proxy(f"Node-{i:02d}", f"node{i}.example") for i in range(n)]
        source = "proxies:\n" + "\n".join(
            "- " + json.dumps(p, ensure_ascii=False) for p in proxies) + "\n"
        results = {}
        for i, p in enumerate(proxies):
            if i == 0:
                results[p["name"]] = ("10.0.0.0", "US", cfg_meta.MAX_NODE_LATENCY + 1, True)
            elif i == 1:
                results[p["name"]] = (None, None, 0, False)
            elif i == 2:
                results[p["name"]] = ("10.0.0.2", "US", cfg_meta.MAX_NODE_LATENCY, True)
            else:
                results[p["name"]] = (f"10.0.0.{i}", "US", 500, True)
        captured = []

        def fake_write(path, entries_cc, auto_names, probing):
            captured.append([p["name"] for p, _, _ in entries_cc])

        with mock.patch.object(update, "source_entries", return_value=[("test", "http://invalid", None)]), \
             mock.patch.object(update, "fetch", return_value=source), \
             mock.patch.object(update, "probe_exits", return_value=results), \
             mock.patch.object(update, "classify_exit_ips", return_value={}), \
             mock.patch.object(update, "write_config", side_effect=fake_write), \
             mock.patch.object(update, "load_us_whitelist", return_value=None):
            rc = update.main()
        self.assertEqual(rc, 0)
        names = [n.rsplit("| ", 1)[-1].strip() for n in captured[0]]
        self.assertNotIn("Node-00", names)  # 5001ms 被过滤
        self.assertIn("Node-02", names)     # 恰好 5000ms 保留
        self.assertIn("Node-01", names)     # 未验证节点仍保留
        self.assertEqual(len(names), n - 1)


if __name__ == "__main__":
    unittest.main()
