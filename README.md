# clash-sub

[![Update free subscription](https://github.com/1305156874-maker/clash-sub/actions/workflows/update.yml/badge.svg)](https://github.com/1305156874-maker/clash-sub/actions/workflows/update.yml)
[![Tests](https://github.com/1305156874-maker/clash-sub/actions/workflows/tests.yml/badge.svg)](https://github.com/1305156874-maker/clash-sub/actions/workflows/tests.yml)

自动聚合、去重、修正的免费 Clash / Mihomo 订阅，**每小时由 GitHub Actions 自动更新**（UTC 每小时第 23 分钟）。

> 免费节点来自公开订阅池，不稳定、不私密，仅适合临时或测试用途，不要用来登录网银、邮箱等敏感账号。

## 订阅地址

FlClash → 配置 → 添加配置 → 链接。任选一个能访问的地址即可（各线路指向同一份配置，Pages 更新可能晚几分钟）：

**完整版**

- GitHub Pages（推荐，已启用）：`https://1305156874-maker.github.io/clash-sub/clash.yaml`
- jsDelivr CDN（国内一般可访问）：`https://cdn.jsdelivr.net/gh/1305156874-maker/clash-sub@main/clash.yaml`
- gh-proxy 镜像：`https://gh-proxy.com/https://raw.githubusercontent.com/1305156874-maker/clash-sub/main/clash.yaml`
- GitHub Raw（直连，国内可能超时）：`https://raw.githubusercontent.com/1305156874-maker/clash-sub/main/clash.yaml`

**精简版**（排除 Au1rxx 的大规模来源，体积更小）

- GitHub Pages：`https://1305156874-maker.github.io/clash-sub/clash-lite.yaml`
- jsDelivr CDN：`https://cdn.jsdelivr.net/gh/1305156874-maker/clash-sub@main/clash-lite.yaml`
- gh-proxy 镜像：`https://gh-proxy.com/https://raw.githubusercontent.com/1305156874-maker/clash-sub/main/clash-lite.yaml`
- GitHub Raw：`https://raw.githubusercontent.com/1305156874-maker/clash-sub/main/clash-lite.yaml`

在 FlClash 里编辑该配置，打开「自动更新」，间隔建议设为 60～180 分钟。免费节点衰减很快，24 小时更新一次通常太慢。

如果 Fork 了本项目，需要先在仓库 **Settings → Pages → Deploy from a branch** 中启用一次（分支 `main`，目录 `/ (root)`）。

## 它做了什么

`update.py` 会拉取下面这些公开免费订阅源（Au1rxx 按国家拆分文件，用于补充国家信息）：

| 来源 | 地址 |
| --- | --- |
| Free-Nodes | https://735754647.github.io/Free-Nodes/clash.yaml |
| proxypool | https://raw.githubusercontent.com/snakem982/proxypool/main/source/clash-meta-2.yaml |
| shaoyouvip | https://raw.githubusercontent.com/shaoyouvip/free/main/mihomo.yaml |
| zhuhaiuk | https://raw.githubusercontent.com/zhuhaiuk/free-nodes/main/clash_config.yaml |
| haiwanai | https://raw.githubusercontent.com/haiwanai/free-nodes/main/sub.yaml |
| ermaozi | https://raw.githubusercontent.com/ermaozi01/free_clash_vpn/main/subscribe/clash.yml |
| FreeHarbor | https://raw.githubusercontent.com/Leechuihui/FreeHarbor/main/clients/clash.yaml |
| jifeng250 | https://raw.githubusercontent.com/jifeng250/free-nodes/main/clash.yaml |
| Agumuzi | https://raw.githubusercontent.com/Agumuzi/crhopper/main/CR-Hopper.yaml |
| looomix | https://raw.githubusercontent.com/looomix/Node-Configs/main/configs/clash/config.yaml |
| Au1rxx | https://raw.githubusercontent.com/Au1rxx/free-vpn-subscriptions/main/output/by-country/clash-{国家}.yaml |

处理流程：

1. 只提取 `proxies` 列表，逐一校验 `name / type / server / port`，清理控制字符、裁剪超长名称、重名加序号，并按内容去重（合并同一物理节点的不同写法）。
2. **真实出站探测**：用 mihomo 内核给每个节点开一个本地临时端口，并发访问 Cloudflare `/cdn-cgi/trace`（失败时退回 ip-api.com）获取实际出口 IP 与国家，再测一次 `https://www.gstatic.com/generate_204` 并记录耗时。探测副本会临时开启 `skip-cert-verify`，但**输出配置保留来源的原始设置，不会强制写入 `skip-cert-verify: true`**；来源中的 `skipCertVerify`、`skip_cert_verify` 等别名统一规范为 `skip-cert-verify`（只改键名，不改值）。
3. 对去重后的出口 IP 通过 ipwho.is / ip-api.com / api.ipapi.is 交叉识别网络类型：`住宅`、`机房`、`移动`、`商宽`、`其他`；结果缓存到 `ip_type_cache.json`（7 天有效，保留 30 天）。
4. 按真实出站国家分组并重写节点名，格式为 `🇺🇸 美国·机房 | 原名称`、`🇯🇵 日本·住宅 | 原名称`；未验证节点保留原名放进 `❓ 未验证` 组。
5. **控制策略组规模**：`AUTO` 只保留同时通过两项探测、耗时不超过 4 秒的节点，并按延迟取前 100 个；`住宅宽带` 只取延迟最低的前 50 个住宅节点；国家/地区组内先排两项探测达标的、再按延迟排序。这样避免复制全量节点导致循环测速压力过大。
6. 探测不可用或没有候选时会回退：按节点名识别国家，AUTO 退化到已验证节点中延迟最低的前 N 个；若全部未验证，也最多放前 N 个以保证配置合法。无论哪种情况，**都不会再把全部节点塞进 AUTO**。
7. 生成后先自检 YAML 可解析、数量与引用一致、AUTO 非空且不超过上限，再写入 `clash.yaml` / `clash-lite.yaml`。单个来源失败会自动跳过，不影响其他来源。
8. 提交变更后触发 GitHub Pages 重建，并调用 jsDelivr purge 刷新 CDN 缓存。

## 节点命名与策略组

节点名格式：`🇺🇸 美国·机房 | 原名称`、`🇯🇵 日本·住宅 | 原名称`。

| 策略组 | 类型 | 内容 |
| --- | --- | --- |
| `PROXY` | select | `AUTO`、`住宅宽带`（有住宅节点时）、各国家/地区组、`❓ 未验证`、`DIRECT` |
| `AUTO` | url-test | 两项探测达标节点按延迟排序的 Top N（默认 100 个） |
| `住宅宽带` | url-test | 已验证且 IP 类型为「住宅」的节点 Top N（默认 50 个），没有住宅节点时不生成 |
| 各国/地区 | select | 已验证节点，按真实出口国家分组 |
| `❓ 未验证` | select | 本轮探测失败的节点，不会进入 AUTO |

- 健康检查地址为 `https://www.gstatic.com/generate_204`，间隔默认 300 秒，超时 5000 毫秒，`lazy: true`。
- `住宅宽带` 与 `AUTO` 可能重叠（住宅节点同时进入两个组），两组规模都已限制，最多分别 100 / 50 个。
- 规则：`GEOSITE,private,DIRECT`、`GEOIP,private,DIRECT,no-resolve`、`GEOSITE,cn,DIRECT`、`GEOIP,CN,DIRECT`、`MATCH,PROXY`。

### 可调参数

可以在 `.github/workflows/update.yml` 的 `env` 中调整，也可以本地用环境变量覆盖：

| 变量 | 默认值 | 说明 |
| --- | --- | --- |
| `AUTO_MAX_NODES` | `100` | AUTO 组最多节点数 |
| `RESIDENTIAL_MAX_NODES` | `50` | 住宅宽带组最多节点数 |
| `AUTO_TEST_INTERVAL` | `300` | url-test 健康检查间隔（秒，最小 30） |
| `IP_CACHE_FILE` | `ip_type_cache.json` | IP 类型缓存文件路径 |
| `MIHOMO_BIN` | `/tmp/mihomo` | mihomo 内核路径 |
| `PROBE_WORKERS` | `64` | 并发出站探测线程数 |
| `PROBE_BASE_PORT` | `21000` | 探测用本地端口起始值 |

## 关于「节点超时」的说明

- 自动探测是在 **GitHub Actions 的美国服务器**上跑的，只能说明「美国服务器能连通」，不等于你所在网络能连通。免费节点质量波动大、多人共用出口 IP，密钥也可能随时失效。
- 此前 AUTO 包含全部已验证节点（数千个），加上国家组重复引用，会导致策略组测速压力大、界面出现大量超时。现在 AUTO 已限制为延迟最低的 Top N；如果本地仍大面积超时，优先在 `PROXY` 中手动选择国家组或 `住宅宽带` 里本地实测延迟低的节点。
- 建议把自动更新间隔设为 60～180 分钟；FlClash 测速超时保持 5000～8000 毫秒（设成 1000/2000 毫秒会把很多正常节点判成超时）；不要一次测「全部策略组」，先测单个组或候选节点。
- GitHub Actions 的探测结果与本地网络差异较大时，以本地测速结果为准。

## 手动运行

需要 Python 3.10+。

```bash
pip install -r requirements.txt
python update.py          # 没有 mihomo 内核时会跳过真实探测，退回按节点名分组
python -m unittest discover -s tests -v
```

## 项目结构

| 文件 | 作用 |
| --- | --- |
| `update.py` | 抓取、去重、选择 AUTO、写出配置 |
| `probe.py` | mihomo 真实出站探测 |
| `ip_lookup.py` / `ip_info.py` | IP 类型识别、节点命名、缓存 |
| `render.py` | 生成并自检 YAML |
| `cfg_meta.py` / `sources_meta.py` / `countries_dict.py` | 常量、订阅来源、国家/地区表 |
| `tests/test_core.py` | 单元测试：去重、命名、策略组上限、证书设置、端到端流程 |
| `.github/workflows/update.yml` | 每小时更新并发布订阅 |
| `.github/workflows/tests.yml` | 推送 / PR 自动运行测试 |

## 注意

- 节点全部来自公开免费订阅，**不稳定且不私密**，不要用它们登录网银、邮箱等敏感账号。
- 想增删来源，改 `sources_meta.py` 顶部的 `SOURCES` 列表后提交即可，Actions 会自动重建。
- `clash.yaml` / `clash-lite.yaml` 是生成物，由 Actions 自动提交，请不要手动修改。
