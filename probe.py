"""真实出站探测：临时 mihomo + 每节点本地端口。"""
from __future__ import annotations

import concurrent.futures
import json
import os
import shutil
import socket
import subprocess
import tempfile
import time
import urllib.request
from pathlib import Path

MIHOMO_BIN = os.environ.get("MIHOMO_BIN", "/tmp/mihomo")
PROBE_BASE_PORT = int(os.environ.get("PROBE_BASE_PORT", "21000"))
PROBE_WORKERS = int(os.environ.get("PROBE_WORKERS", "192"))
PROBE_TIMEOUT = 6              # 单次探测请求超时（秒）
MAX_AUTO_LATENCY = 4000        # 进入 AUTO 组的最大探测耗时（毫秒）


def _probe_one(port: int) -> tuple[str | None, str | None, int, bool]:
    """返回 (出口IP, 国家代码, 探测耗时ms, gstatic_204是否通)。"""
    proxy_url = f"http://127.0.0.1:{port}"
    opener = urllib.request.build_opener(
        urllib.request.ProxyHandler({"http": proxy_url, "https": proxy_url})
    )
    ip = loc = None
    elapsed = 0
    t0 = time.time()
    trace_timed_out = False
    try:
        with opener.open("https://www.cloudflare.com/cdn-cgi/trace", timeout=PROBE_TIMEOUT) as resp:
            body = resp.read().decode("utf-8", "replace")
        elapsed = int((time.time() - t0) * 1000)
        info = dict(line.split("=", 1) for line in body.splitlines() if "=" in line)
        cand = (info.get("loc") or "").strip().upper()
        if len(cand) == 2 and cand.isalpha():
            ip, loc = info.get("ip"), cand
    except Exception as exc:  # noqa: BLE001
        reason = getattr(exc, "reason", exc)
        trace_timed_out = (
            isinstance(reason, (TimeoutError, socket.timeout))
            or int((time.time() - t0) * 1000) >= int(PROBE_TIMEOUT * 1000 * 0.85)
        )
    if not loc and not trace_timed_out:
        try:  # 备选：ip-api.com（trace 已超时的节点大概率不通，直接跳过省一个超时）
            t0 = time.time()
            with opener.open("http://ip-api.com/json/?fields=status,countryCode,query", timeout=PROBE_TIMEOUT) as resp:
                data = json.loads(resp.read().decode("utf-8", "replace"))
            elapsed = int((time.time() - t0) * 1000)
            if data.get("status") == "success":
                cand = (data.get("countryCode") or "").strip().upper()
                if len(cand) == 2 and cand.isalpha():
                    ip, loc = data.get("query"), cand
        except Exception:  # noqa: BLE001
            pass
    if not loc:
        return None, None, 0, False

    # 再测一次 FlClash 默认测速 URL，避免「能连 Cloudflare 但测速页超时」的节点混进 AUTO
    gstatic_ok = False
    try:
        with opener.open("https://www.gstatic.com/generate_204", timeout=PROBE_TIMEOUT) as resp:
            resp.read()
            status = resp.status
        gstatic_ok = status in (200, 204)
    except Exception:  # noqa: BLE001
        gstatic_ok = False
    return ip, loc, elapsed, gstatic_ok


def probe_exits(proxies: list[dict]) -> dict[str, tuple[str | None, str | None, int, bool]]:
    """起一个临时 mihomo，每个节点开一个本地 mixed 监听端口，并发探测真实出口 IP/国家/延迟。"""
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
        ready = False
        for _ in range(40):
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
        results: dict[str, tuple[str | None, str | None, int, bool]] = {}
        with concurrent.futures.ThreadPoolExecutor(max_workers=PROBE_WORKERS) as pool:
            futures = {pool.submit(_probe_one, PROBE_BASE_PORT + i): p["name"] for i, p in enumerate(proxies)}
            for fut in concurrent.futures.as_completed(futures):
                name = futures[fut]
                try:
                    results[name] = fut.result()
                except Exception:  # noqa: BLE001
                    results[name] = (None, None, 0, False)
        ok = sum(1 for r in results.values() if r[1])
        print(f"  出站探测完成：{ok}/{len(proxies)} 个节点拿到出口，耗时 {time.time() - t0:.0f}s")
        return results
    finally:
        if proc is not None:
            proc.terminate()
            try:
                proc.wait(timeout=5)
            except Exception:  # noqa: BLE001
                proc.kill()
        shutil.rmtree(workdir, ignore_errors=True)
