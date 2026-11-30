# 国际新闻源只读审计（2026-11-30）

## 范围和方法

[PR #15](https://github.com/MVVVVK/OughtGather/pull/15) 已合并；本分支基于 main `8dc7c7a`。未读取 GitHub 生产 `CONFIG_JSON` 或任何凭据。用户随后提供了九个公开 RSS 地址、各源上限及非敏感格式作为对照；不将这些数据视为已核对的 GitHub Secret。每源文章语言由用户提供，EPUB 界面语言环境变量的实际值仍未知。

[公开诊断 run 46334050650](https://github.com/MVVVVK/OughtGather/actions/runs/46334050650) 在北京时间 2026-11-30 09:18 左右，复用 PR #8 的 `rss_probe.py` 一轮采样：27 个公开 URL、四线程，无密钥、生产数据、文章网页正文或 AI 调用。只保存统计和哈希，不保存标题、正文或摘要。输入为[候选清单](data/quality_sources_2026-11.json)，[汇总](data/quality-sources-snapshot-2026-11-30.json)可复核；在符合条款和 robots 的环境可运行 `python scripts/rss_diagnostics/rss_probe.py docs/data/quality_sources_2026-11.json report.json`。robots 禁止、跳转或不可用时保守停止，不跟随跳转；结果仅代表该次 Runner。

有效仅指标题非空且链接语法为 HTTP(S)，不代表实际文字新闻或原文可达；媒体提示来自标题、标签及路径的启发式标记，不等于视频比例。摘要均值是清洗字符数，不代表可读性；逐篇内容质量、原创身份、体育和地方琐事比例、实际链接 HTTP 成功及 AI 授权均未测，不能当作零。单次快照不能证明持续更新，可参考 [11 月 24 日诊断](RSS_DIAGNOSTICS_2026-11-24.md)。

| 候选 | robots / feed 状态 | 有效标题链接 | 最新发表（北京） | feed 更新（北京） | 摘要非空 / 均值字数 | 媒体提示 |
|---|---|---:|---|---|---|---|
| BBC World | 200/200 RSS rss20 | 27 | 2026-11-30 05:25:49 | 2026-11-30 09:18:00 | 27/27, 121.2 | 3/27 |
| The Guardian World | 200/200 RSS rss20 | 45 | 2026-11-30 08:34:39 | 2026-11-30 09:08:13 | 45/45, 615.4 | 2/45 |
| The Guardian Business | 200/200 RSS rss20 | 40 | 2026-11-30 02:05:26 | 2026-11-30 09:14:06 | 40/40, 658.1 | 4/40 |
| NPR News | 404/200 RSS rss20 | 10 | 2026-11-30 06:23:49 | 2026-11-30 09:13:18 | 10/10, 159.6 | 0/10 |
| NPR World | 404/200 RSS rss20 | 10 | 2026-11-30 06:23:49 | 2026-11-30 09:10:04 | 10/10, 147.2 | 0/10 |
| Al Jazeera English | 200/200 RSS rss20 | 25 | 2026-11-30 08:47:55 | 2026-11-30 08:47:55 | 25/25, 106.1 | 14/25 |
| Al Jazeera Middle East | robots 200；http_error；feed HTTP 404 | 未知 | 未知 | 未知 | 未知 | 未知 |
| Le Monde — Une | 200/200 RSS rss20 | 16 | 2026-11-30 06:53:22 | 2026-11-30 09:15:27 | 16/16, 240.7 | 2/16 |
| Le Monde — International | 200/200 RSS rss20 | 20 | 2026-11-30 05:23:03 | 2026-11-30 09:14:30 | 20/20, 238.6 | 2/20 |
| Le Monde — Économie | 200/200 RSS rss20 | 20 | 2026-11-30 03:11:09 | 2026-11-30 09:18:06 | 20/20, 253.4 | 1/20 |
| Africanews — English | 200/200 RSS rss20 | 50 | 2026-11-30 05:25:41 | 2026-11-30 05:25:41 | 50/50, 188.4 | 2/50 |
| Africanews — Français | 200/200 RSS rss20 | 50 | 2026-11-30 05:31:37 | 2026-11-30 05:31:37 | 50/50, 219.1 | 1/50 |
| RFI — Afrique | 200/200 RSS rss20 | 26 | 2026-11-30 07:05:46 | 2026-11-30 07:56:06 | 26/26, 441.4 | 0/26 |
| Euronews English | 200/200 RSS rss20 | 50 | 2026-11-30 06:30:29 | 2026-11-30 06:30:29 | 50/50, 188.6 | 9/50 |
| France 24 Français | 200/200 RSS rss20 | 24 | 2026-11-30 09:11:16 | 2026-11-30 09:14:05 | 21/24, 288.6 | 3/24 |
| France 24 — Moyen-Orient | 200/200 RSS rss20 | 30 | 2026-11-30 05:42:24 | 2026-11-30 08:43:52 | 30/30, 347.1 | 1/30 |
| Reuters legacy Top News | robots 未知；network_error；feed HTTP 未知/未请求 | 未知 | 未知 | 未知 | 未知 | 未知 |
| Google News search site:reuters.com | robots 200；robots_disallowed；feed HTTP 未知/未请求 | 未知 | 未知 | 未知 | 未知 | 未知 |
| Bloomberg www news | 200/200 RSS rss20 | 20 | 2026-11-30 09:11:07 | 2026-11-30 09:17:35 | 20/20, 189.7 | 6/20 |
| Bloomberg feeds news | robots 301；robots_unavailable；feed HTTP 未知/未请求 | 未知 | 未知 | 未知 | 未知 | 未知 |
| Bloomberg www economics | 200/200 RSS rss20 | 5 | 2026-11-30 08:56:26 | 2026-11-30 09:16:19 | 5/5, 205 | 1/5 |
| Bloomberg feeds economics | robots 301；robots_unavailable；feed HTTP 未知/未请求 | 未知 | 未知 | 未知 | 未知 | 未知 |
| Bloomberg www business | 200/200 RSS rss20 | 20 | 2026-11-30 08:59:12 | 2026-11-30 09:17:08 | 20/20, 63.2 | 13/20 |
| Bloomberg feeds business | robots 301；robots_unavailable；feed HTTP 未知/未请求 | 未知 | 未知 | 未知 | 未知 | 未知 |
| Bloomberg www markets | 200/200 RSS rss20 | 20 | 2026-11-30 09:00:00 | 2026-11-30 09:17:13 | 20/20, 223.3 | 4/20 |
| Bloomberg feeds markets | robots 301；robots_unavailable；feed HTTP 未知/未请求 | 未知 | 未知 | 未知 | 未知 | 未知 |
| AP Top Stories via Flipboard | 200/200 RSS rss20 | 29 | 2026-11-28 18:23:59 | 未知 | 29/29, 297.8 | 0/29 |

## 同窗口比较与来源决定

精确匹配只比较规范化 URL 或完全相同的标题；未匹配不证明不同事件，跨语种和改写会漏判。

- Guardian World 保留为用户指定核心。World → Business 的 40 条中 4 条精确匹配；Business 经济方向值得未来审核，但 AI 权利存在明确障碍，不建议新增。
- Le Monde 保留为用户指定核心。Une → International 的 20 条中 9 条精确匹配；Une → Économie 为 2/20；International → Économie 为 0/20。经济和国际栏目有未匹配条目，独立报道增量尚未证实；不得据此无限叠加。
- NPR News → World 各 10 条、4 条精确匹配。World 按栏目定位更适合国际新闻，但人工质量、原文链接有效性和外部 AI 许可未知；暂缓替换。
- Africanews 法语 → RFI Afrique 的 26 条中 0 条精确匹配；跨机构同事件可能标题不同，不代表 26 条独立报道。两者的个人 EPUB 和 AI 许可范围未确认，暂缓新增。
- Al Jazeera 综合解析成功，媒体提示 14/25 不等于全部是体育；中东候选 URL 返回 404，不推荐该地址。France 24 Moyen-Orient 成功解析，但许可和事件增量尚未确认，暂缓新增。Euronews 的独立增量和权利同样未知，暂缓。
- Bloomberg 的 `www` Economics、Business、Markets 分别 5、20、20 条，与综合 20 条相比精确重合 2、5、7 条；Business 媒体提示 13/20，Economics 样本仅 5 条，长期质量不能下结论。四个 `feeds.bloomberg.com` 地址的 robots 返回 301，本工具未请求 feed，不能推断目标或内容等价。
- Reuters 旧地址网络错误；Google News 定向检索 robots 禁止自动探测，feed 未请求，故原始媒体识别、原文链接、摘要及去重均未知。Google 不是 Reuters 官方 feed。[Reuters Connect](https://liaison.thomsonreuters.com/page/rss-feeds-tech-notes) 官方新闻投递需认证，费用和具体许可须咨询。
- AP Flipboard 已解析但第三方转发及 AI 权利未知，暂缓。Financial Times、The Economist 和其他二梯队未在本轮测试，不假装已验收。

## 使用与许可（非法律结论）

- [Guardian 条款](https://www.theguardian.com/help/terms-of-service)涵盖 RSS，未经事先书面批准限制 AI 使用，涵盖元数据。Shadow 模式下 `CandidateCollector` 收集 RSS 标题和摘要供 AI 使用；只改 `CONFIG_JSON` 或 `full_text=N` 无法排除单个来源。保留 Guardian 同时启用现有 Shadow 时，未经许可不能声称合规。
- [Le Monde RSS 条款](https://www.lemonde.fr/le-monde-et-vous/article/2025/07/14/les-flux-rss-du-monde-fr_5498778_3237.html)限严格个人、非职业、非集体用途；付费内容与 RSS 不同，第三方 AI 权利未知。
- [Bloomberg 条款](https://www.bloomberg.com/tos)限制自动访问及再利用，需确认书面许可；本次进行了有限 RSS 技术探测，HTTP 200 不代表生产自动抓取、第三方 AI 或正文授权，故不推荐接入。
- [NPR 权利说明](https://www.wbur.org/npr/179881519/rights-and-permissions-information)限个人非商业 RSS 或特定非营利用途；AI 处理需核对适用条款或另行许可。BBC、Al Jazeera、RFI、France 24、Africanews 和聚合方的 EPUB 转换、保存及外部 AI 具体许可和费用仍未知。
- 未绕过付费墙。`full_text=N` 仍可能读取 feed 自带的 `content:encoded`，不能保证只保留短摘要。上线前需核对私人使用、保留期限及向外部模型传输的许可。

## 参考清单与候选配置对照

[完整九源候选配置](data/core-reader-review.json) 可由当前配置解析器读取。它依据用户提供的非敏感参考清单，不声称是已读取的生产 Secret。全局 limit 为 2，各源上限总计 18，与参考清单的 9×2 相同；真实文章数受来源、去重、质量和失败影响，不保证每天相同。继承参考清单的 `full_text`、`text_news_priority`、`accept_summary`、`keep_link`、图片与各源语言设置，并未更改正式选稿算法。以下上限是数量控制，不是媒体权重或地区保底。

| 来源 | 候选操作 | 上限变化 | 依据和局限 |
|---|---|---:|---|
| BBC World | 保留 | 2 → 3 | 用户核心源；补偿以下两个源的减量；单日实测，无法保证全球代表性。 |
| Guardian World | 保留 | 2 → 2 | 用户核心源；现有 Shadow 的 Guardian AI 许可未确认，上线前需解决。 |
| NPR News | 保留；World 暂缓替换 | 2 → 2 | World 的栏目定位更合适，但个人 EPUB 和第三方 AI 权利未确认；不能把未完成验收的源加入生产。 |
| Al Jazeera English | 保留 | 2 → 1 | 综合源含较多媒体提示且用户反馈体育偏多；保留中东视角，也可能漏掉重要新闻。 |
| Euronews English | 保留 | 2 → 1 | 独立事件增量尚未证实；减少重复风险，不声称已证明其报道无价值。 |
| Le Monde Une | 保留 | 2 → 3 | 用户核心法语源；补偿上述减量，不等于 International/Économie 已完成独立性验收。 |
| France 24 Français | 保留 | 2 → 2 | 保持法语来源和原设置；中东分栏待权利及增量确认。 |
| RFI Français | 保留 | 2 → 2 | 保持法语综合源；本轮未对综合源重新采样，不能将 Afrique 数据当作综合结果。 |
| Africanews Français | 保留 | 2 → 2 | 保持既有非洲来源；无法保证每日出现合格非洲报道。 |

候选未添加 Reuters、Bloomberg、NPR World 或其他权利未确认的新源。它是完整可解析的候选，**不是已获权利审核、可直接投入当前 Shadow 流程的生产推荐**。用户已说明 Guardian AI 权利尚未取得或不确定，而现有系统无法通过来源配置将 Guardian 排除在 Shadow 之外；其他媒体的正文提取和外部 AI 权利同样未充分确认。需要逐源确认许可并解决 Guardian 的使用边界，才能安全地决定是否复制到 Secret；本 PR 不改变 AI 模式或生产配置。`full_text=N` 不保证只读取摘要；沿用参考清单的 `full_text=Y` 并不意味着已获得正文再利用许可。各源 `epub_language` 已保留；EPUB 界面语言由外部 `EPUB_LANGUAGE` 决定，当前值未知且未修改。

未来再以多天样本、已授权内容和人工事件级复核决定 NPR World、Guardian Business、Le Monde International/Économie 及非洲、中东专业源是否替换某现有源。评估媒体权重、地区保底和体育文化价值需单独设计、离线回放，不能由当前单次快照证明。
