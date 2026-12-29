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
3. 按国家/地区生成策略组：`PROXY`（select：AUTO + 各国分组 + DIRECT）、`AUTO`（url-test 全部节点），以及 🇭🇰 香港 / 🇹🇼 台湾 / 🇯🇵 日本 / 🇸🇬 新加坡 / 🇺🇸 美国 … 等几十个国家分组（select，组内就是该国节点）+ 国内直连规则；
4. 国家识别优先级：节点名开头的国旗 emoji → 开头国家代码（如 `US - xx`）→ 中文国名 → 英文国名，识别不出的归入「🌍 其他」；
5. 自检生成的 YAML 能被正常解析后才写入 `clash.yaml` / `clash-lite.yaml`；单个来源挂掉会自动跳过，不影响其他来源；
6. 更新后自动调用 jsDelivr 的 purge 接口刷新 CDN 缓存。

## 手动运行

```bash
pip install pyyaml
python update.py
```

## 注意

- 节点全部来自公开免费订阅，**不稳定且不私密**，不要用它们登录网银、邮箱等敏感账号。
- 想增删来源，改 `update.py` 顶部的 `SOURCES` 列表后提交即可，Actions 会自动重建。
