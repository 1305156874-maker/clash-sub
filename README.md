# clash-sub

自动聚合、去重并修正后的免费 Clash / Mihomo 订阅，**每小时由 GitHub Actions 自动更新**（UTC 每小时 23 分触发）。

## 订阅地址（FlClash → 配置 → 添加配置 → 链接）

- 完整版（含全部来源，约 2000 节点）
  `https://raw.githubusercontent.com/1305156874-maker/clash-sub/main/clash.yaml`
- 精简版（不含超大节点池来源，约 400 节点，手机加载更快）
  `https://raw.githubusercontent.com/1305156874-maker/clash-sub/main/clash-lite.yaml`

在 FlClash 里编辑该配置，打开「自动更新」，间隔按需设为 60～360 分钟即可持续刷新。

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
| Au1rxx | https://raw.githubusercontent.com/Au1rxx/free-vpn-subscriptions/main/output/clash.yaml |

然后：

1. 只提取 `proxies` 列表，逐一校验 `name / type / server / port`；
2. 清理控制字符、裁剪超长名称、重名自动加序号、按内容去重；
3. 生成统一配置：`PROXY`（select）/ `AUTO`（url-test）两个策略组 + 国内直连规则；
4. 自检生成的 YAML 能被正常解析后才写入 `clash.yaml` / `clash-lite.yaml`；单个来源挂掉会自动跳过，不影响其他来源。

## 手动运行

```bash
pip install pyyaml
python update.py
```

## 注意

- 节点全部来自公开免费订阅，**不稳定且不私密**，不要用它们登录网银、邮箱等敏感账号。
- 想增删来源，改 `update.py` 顶部的 `SOURCES` 列表后提交即可，Actions 会自动重建。
