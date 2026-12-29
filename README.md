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
3. **真实出站探测**：用 mihomo 内核给每个节点开一个本地临时端口，并发访问 Cloudflare `/cdn-cgi/trace`（失败时退回 ip-api.com）拿到**实际出口 IP 与国家**，再测一次 `https://www.gstatic.com/generate_204`（即 FlClash 默认测速地址）并记录耗时；
4. **按出口 IP 查询 IP 类型**：对去重后的出口 IP 通过 ipwho.is（优先）/ ip-api.com / api.ipapi.is 识别网络属性，标签为 `住宅`（普通家庭/运营商宽带）、`机房`（云服务器/数据中心）、`移动`（移动网络）、`商宽`（商业宽带）、`其他`。结果缓存到 `ip_type_cache.json`（7 天有效），避免重复查询触发限流；
5. 按真实出站国家分组并修正名称：节点名写成 `🇺🇸 美国·机房 | 原名称`、`🇩🇪 德国·住宅 | 原名称` 这种格式，同时放进对应国家分组；没连通的节点保留原名放进「❓ 未验证」分组（不进 AUTO，也不能因此断言它在你手机上一定不通）；
6. 策略组结构：`PROXY`（select：AUTO + 各国分组 + ❓ 未验证 + DIRECT）、`AUTO`（url-test，仅包含同时通过 Cloudflare 与 gstatic 204、且探测耗时不超过 4 秒的节点；测速地址 `https://www.gstatic.com/generate_204`，间隔 180 秒），各国分组为 select；规则仍是国内直连 / 其余走 PROXY；
7. 探测不到或内核不可用时自动退回「按节点名识别国家」的老逻辑（节点名开头国旗 → 国家代码 → 中文国名 → 英文国名，识别不出的进「🌍 其他」）；
8. 自检生成的 YAML 能被正常解析后才写入 `clash.yaml` / `clash-lite.yaml`；单个来源挂掉会自动跳过，不影响其他来源；
9. 更新后自动调用 jsDelivr 的 purge 接口刷新 CDN 缓存。

## 关于「节点超时」的说明

- 自动探测是在 **GitHub Actions 的美国服务器**上跑的，而你在国内手机网络上连接节点，中间隔着国际出口与运营商链路，因此「美国服务器能连通」不等于「国内手机测速不超时」。
- 免费节点本身质量波动大、多人共用同一台服务器（很多节点实际共享同一个出口 IP），且密钥随时可能失效。每小时重建一次只能保证大致新鲜。
- 如果手机测速仍有大面积超时，优先用 `PROXY` 手动选具体国家组里延迟低的节点；测速超时设置建议保持默认（FlClash 默认 8000ms），设成 1000/2000ms 会把很多正常节点判成超时。

## 手动运行

```bash
pip install pyyaml
python update.py
```

## 注意

- 节点全部来自公开免费订阅，**不稳定且不私密**，不要用它们登录网银、邮箱等敏感账号。
- 想增删来源，改 `update.py` 顶部的 `SOURCES` 列表后提交即可，Actions 会自动重建。
