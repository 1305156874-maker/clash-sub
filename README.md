# clash-sub

自动聚合、去重并修正后的免费 Clash / Mihomo 订阅，**每小时由 GitHub Actions 自动更新**（UTC 每小时 23 分触发）。

## 订阅地址（FlClash → 配置 → 添加配置 → 链接）

任选一个能连上的地址即可，内容完全一样：

**1. GitHub Pages（推荐；需先在仓库 Settings → Pages 启用一次）**
- 完整版：`https://1305156874-maker.github.io/clash-sub/clash.yaml`
- 精简版：`https://1305156874-maker.github.io/clash-sub/clash-lite.yaml`

**2. jsDelivr CDN（国内一般可访问，每次更新后自动刷新缓存）**
- 完整版：`https://cdn.jsdelivr.net/gh/1305156874-maker/clash-sub@main/clash.yaml`
- 精简版：`https://cdn.jsdelivr.net/gh/1305156874-maker/clash-sub@main/clash-lite.yaml`

**3. gh-proxy 镜像**
- 完整版：`https://gh-proxy.com/https://raw.githubusercontent.com/1305156874-maker/clash-sub/main/clash.yaml`
- 精简版：`https://gh-proxy.com/https://raw.githubusercontent.com/1305156874-maker/clash-sub/main/clash-lite.yaml`

**4. GitHub Raw（直连，国内可能超时）**
- 完整版：`https://raw.githubusercontent.com/1305156874-maker/clash-sub/main/clash.yaml`
- 精简版：`https://raw.githubusercontent.com/1305156874-maker/clash-sub/main/clash-lite.yaml`

在 FlClash 里编辑该配置，打开「自动更新」，间隔按需设为 60～360 分钟即可持续刷新。

## 启用 GitHub Pages（只需做一次）

仓库页面 → **Settings** → **Pages** → **Build and deployment**：
- Source 选 **Deploy from a branch**
- Branch 选 **main**，目录选 **/ (root)** → **Save**

等 1～2 分钟，上面的 `github.io` 地址即可使用。

## 它做了什么

`update.py` 会依次拉取下面这些公开免费订阅源：

| 来源 | 地址 |
| --- | --- |
| Free-Nodes | https://735754647.github.io/Free-Nodes/clash.yaml |
| proxypool | https://raw.githubusercontent.com/snakem982/proxypool/main/source/clash-meta-2.yaml |
| shaoyouvip | https://raw.githubusercontent.com/shaoyouvip/free/main/mihomo.yaml |
| zhuhaiuk | https://raw.githubusercontent.com/zhuhaiuk/free-nodes/main/clash_config.yaml |
| haiwanai | https://raw.githubusercontent.com/haiwanai/free-nodes/main/sub.yaml |
| ermaozi | https://raw.githubusercontent.com/ermaozi01/free_clash_vpn/main/subscribe/clash.yml |
| FreeHarbor | https://raw.githubusercontent.com/Leechuihui/FreeHarbor/main/clients/clash.yaml |
| Au1rxx | https://raw.githubusercontent.com/Au1rxx/free-vpn-subscriptions/main/output/by-country/clash-{国家}.yaml（按国家拆分文件，这样能拿到每个节点的国家） |

然后：

1. 只提取 `proxies` 列表，逐一校验 `name / type / server / port`；
2. 清理控制字符、裁剪超长名称、重名自动加序号、按内容去重；
3. **真实出站探测**：用 mihomo 内核给每个节点开一个本地临时端口，并发访问 Cloudflare `/cdn-cgi/trace`（失败时退回 ip-api.com），拿到该节点**实际出口 IP 所在的国家**；
4. 按真实出站国家分组并修正图标：探测成功的节点以真实出口国家为准，归入对应国家分组，并把节点名前缀的国旗/国名改成真实国家（例如名义上标 `🇬🇧 英国 | GBR`、实际出口在波兰的节点会变成 `🇵🇱 波兰 | GBR` 并进「🇵🇱 波兰」组）；没连通、探测不到的节点统一放进「❓ 未验证」分组（保留原名，不进 AUTO）；
5. 策略组结构：`PROXY`（select：AUTO + 各国分组 + ❓ 未验证 + DIRECT）、`AUTO`（url-test 仅包含探测可用的节点），各国分组为 select；规则仍是国内直连 / 其余走 PROXY；
6. 探测不到或内核不可用时自动退回「按节点名识别国家」的老逻辑（节点名开头国旗 → 国家代码 → 中文国名 → 英文国名，识别不出的进「🌍 其他」）；
7. 自检生成的 YAML 能被正常解析后才写入 `clash.yaml` / `clash-lite.yaml`；单个来源挂掉会自动跳过，不影响其他来源；
8. 更新后自动调用 jsDelivr 的 purge 接口刷新 CDN 缓存。

## 手动运行

```bash
pip install pyyaml
python update.py
```

## 注意

- 节点全部来自公开免费订阅，**不稳定且不私密**，不要用它们登录网银、邮箱等敏感账号。
- 想增删来源，改 `update.py` 顶部的 `SOURCES` 列表后提交即可，Actions 会自动重建。
