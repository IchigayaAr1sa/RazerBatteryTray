# 发布节奏与更新成本 / Release cadence & update costs

> 这是业余项目的自我约束，不是对用户的交付承诺或 SLA。

## 原则：可以勤提交，不要勤发稳定版

- `main` 上的提交、本地构建和公开的稳定 Release 是两回事。修复完成、提交代码，不等于马上递增版本并推给所有用户。
- **稳定更新通道只发布经过验证、值得用户更新的一批改动。** 普通改进先积累，建议每 2–4 周或攒够一组有价值的变化再发一个补丁/小版本；不为每个外观微调、文案修正或刚写完的小功能单独发版。
- **仅两类情况优先热修：** 已确认的功能回归/严重 bug/数据或安全问题，以及用户实际无法正常使用核心功能。即便如此，也先本地验证、构建、安装确认，再决定是否推稳定通道。
- 不为同一天内的多次内部尝试连续占用新的版本号。版本号在准备正式发布时才递增；未发布的工作留在 `main`，不写入 OSS 稳定清单。
- 需要尝鲜的贡献者可自行从 `main` 构建或使用 GitHub 上明确标记的预发布版本；预发布不进入 OSS 稳定自动更新通道。
- Voltpebble（原名 RazerBatteryTray）是业余爱好项目：没有固定的发布日历、没有 SLA，也没有“每个 Issue 都必须回一个版本”的承诺；减少发布次数也是维护者可持续维护的一部分。

## 为什么这么做

1. **用户体验。** 一天连更多个版本会让“检查更新”“更新说明”变得吵闹，也增加更新过程中重启托盘对正在使用电脑的打扰。稳定版应让用户感到一次更新解决了一批问题，而不是持续追开发日志。
2. **OSS 流量。** 当前更新清单与约 24 MB 的安装包在 OSS 上，清单请求很小，主要成本是每个客户端下载一次新版本安装包的出站流量。假设 1,000 位活跃用户都升级同一个版本，约等于 24 GB 出站流量/版本；每周一发与每月一发，长期流量差距接近四倍。频繁发布还会在 bucket 中保留更多历史包（存储较小，但不是零）。
3. **客户端实际行为。** 2.0.x 的自动检查是启动 15 秒后、距上次检查超过 20 小时才静默查一次，不会每小时轮询。因此同一天连发多个版本时，多数用户通常只会下载最后看到的那个；但这不能成为频繁发版的理由，且手动检查会立刻看到每个新版本。

## 稳定版发布清单（摘要）

- [ ] 变更已完成并经过离线/无头/必要的实机验证；核心功能回归优先补测试。
- [ ] 版本号、`CHANGELOG.md`、`更新日志.txt`、README/声明同步；构建包完整并通过探针。
- [ ] 先本地安装验收，再决定是否公发；不把 OSS 当测试环境。
- [ ] 正常改进成批发版；热修只处理明确影响使用的回归/严重问题。
- [ ] 签名 manifest 与安装包回读校验一致后才算发布完成。

## 如果用户规模增长：降低 OSS 出站成本的顺序

1. **继续克制发版**——零成本、最有效，也改善体验。
2. **将安装包镜像到 GitHub Releases 等免费/低成本分发源，OSS 只保留签名 manifest**；或主源/备用源分工。更新客户端始终用内置公钥验签 manifest、再校验安装包 SHA-256，托管位置不决定信任。切换前需验证绝对 URL 解析、国内可达性与回退，不在未验证时贸然迁移。
3. 如仍不够，再评估按地域的 CDN/R2 或自建缓存；不提前为假设的规模增加复杂度，也绝不移除签名校验。

英文摘要：Commit freely on `main`, but publish stable releases in deliberate batches (roughly every 2–4 weeks for ordinary improvements). Reserve prompt hotfixes for confirmed regressions, security/data issues, or core-function breakage; validate locally before touching the OSS channel. Auto-update already checks at most once per ~20 hours. If the user base grows, the first and best cost control is fewer releases; the next option is serving large archives from GitHub Releases or another mirror while keeping the small signed manifest as the trust root.
