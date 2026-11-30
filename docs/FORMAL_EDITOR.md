# 正式编辑与九源迁移

## 先确认许可，再启用

[九源迁移配置](data/nine-sources-migration.json) 是完整的 `CONFIG_JSON` 格式：保留参考清单的九个地址、每源旧上限 2 和英法文章语言；为降低开销，示例暂关闭图片及网页全文。**示例中所有授权初值均为 false，不能直接投入生产。** 不要将来源限制或许可未知解释为授权，也不要把 Guardian 发送给 AI：用户尚未确认 Guardian 的外部 AI 许可。

在每个来源的 `metadata.permissions` 中只需确认实际用途：

- `personal_use`：是否允许此个人用途中的阅读、私有存储和规则分析；仅在这些用途均已确认时设为 `true`。
- `automated_collection`：是否允许自动获取 RSS；须单独确认为 `true`。
- `full_text_extraction`：可选，默认拒绝；只有确认网页全文及 feed 内全文的提取和私人存储许可后才设为 `true`，并另将该源 `full_text` 改为 `Y`。
- `external_ai`：可选，默认拒绝；只有确认允许把该来源标题、摘要发送给 DeepSeek 才设为 `true`。个人非商业使用不自动意味着可发送给第三方 AI。

例如，以下只展示字段结构，不是对任何媒体的授权：

```json
"permissions": {"personal_use": false, "automated_collection": false}
```

旧版独立字段仍可读取；已有明确的 `personal_reading`、`storage` 或 `rule_analysis` 拒绝会覆盖合并授权。缺失、非布尔或 false 均不会被视为授权。未授权来源被跳过并输出 Actions 警告；**如果九个来源均未获确认，本次不会生成日报**。这是未知许可下的安全限制，不能以 legacy 回退绕过。其他非 RSS 插件的使用方式不能从配置中可靠确认，本版本会警告并跳过，不要求为未使用的模型填写虚假授权。RSS 摘要本身也可能很长；`full_text=N` 不能证明摘要使用权。

## 正式启用及回滚

1. 用户自行逐源核对个人使用、自动获取及（如需要）全文、外部 AI 的许可。复制示例到用户自己控制的配置编辑器，只将已确认的用途改为 true；保存前核对其他原有设置。不得把示例的 false 当作已授权。
2. 用户自行更新 GitHub Actions 的 `CONFIG_JSON` Secret；本 PR 不读取或更改它。更新后如有来源缺少许可，Actions 输出 `source(s) lack required permission` 警告，可按源核对。UI 语言的 `EPUB_LANGUAGE` 是独立环境配置，示例只设置每源文章语言，不改变 UI 语言。
3. 人工审核并合并 PR 后，用户自行在 Actions Variables 设置 `FORMAL_EDITOR_MODE=basic` 和 `AI_EDITOR_MODE=shadow`。可先人工使用现有 `test_mode`，保持 `run_ai_shadow` 未勾选，以免为验收额外付费；它仍会获取已授权来源，需由用户决定何时执行。无符合条件的 AI 候选时 Shadow 会报告 `no_permitted_candidates`，零次 API 调用，不影响出版。Shadow 的预算和编辑记忆逻辑保持不变。
4. 回滚选稿：将 `FORMAL_EDITOR_MODE` 设置为 `legacy`；来源授权过滤仍生效。若需回滚整个 PR，使用 revert，须认识到这也移除本 PR 的来源权限保护。保留 Secret、去重历史、编辑记忆和 WebDAV 内容；不要运行 Fresh Start 或清空记录。

## 工作方式与限制

默认 `FORMAL_EDITOR_MODE=legacy`，不会自动切换。basic 从每源最多前 50 条 RSS 元数据初筛，最多尝试处理 8 条、接纳 6 条；九源时最多 72 次文章处理尝试（仅授权全文的源可能请求网页）。每源并行执行，现有请求超时约 10 秒且可能有浏览器回退，因此无法保证完成于工作流现有 10 分钟期限内。只对最终选中的文章下载图片，basic 下沿用现有 EPUB 图片下载机制并将本次上限降为 36；示例默认关闭图片。现有 Shadow 调用/令牌/时间预算不变。未做真实线上耗时或付费测试。

basic 复用 B3 的特征与保守关系，按候选竞争最多 18 篇，不强制凑满；BBC World、The Guardian World、Le Monde Une 默认有小幅加分，可通过 Actions Variable `FORMAL_EDITOR_PRIORITIES` 的 JSON 对象调整（-1 至 1）。基础评分允许文化、历史、科学、语言和社会观察等非政治经济报道，新闻时效和正文信息量仅有适度加分。非洲和中东各优先一个有地点、报道证据且非普通体育的候选，缺额不强凑。关键词不是语义证明，地区归属和公共价值仍需实际阅读核对。

初筛、配置解析或 basic 选稿发生异常时，自动回退至授权范围内的 legacy：恢复原 feed 顺序及每源上限、检查基本内容质量、总数不超过 18，并输出固定类别 `metadata_preselection_failed`、`invalid_editor_configuration`、`editor_unavailable` 或 `editor_error`。不会直接出版扩大的候选池。候选预先限于每源前 50 条，回退只能使用本次已处理的数据，不能保证与未发生错误的完整 legacy 运行逐字节一致。

同一 URL 保守去重；不同 URL 的同事件只有较强规则证据才合并，带新细节的后续报道可保留，但不保证判断其信息增量。既有历史去重仍按 URL：已出版 URL 原地更新不会重新入选。AI 校验输出只包含固定错误类别，不保存错误响应或密钥；既有日志不足以确定历史三次降级的具体类别。

## 自编样本对比

同一组虚构候选、每源旧上限 2、总容量 4 的离线对比：

| legacy | basic |
|---|---|
| 社区面包店 | 国际贸易协定 |
| 游客孤立遇袭 | 语言档案与历史 |
| 加纳普通足球赛 | 也门胡塞武装袭击影响航运 |
| 也门胡塞武装袭击 | 肯尼亚议会通胀政策 |

这只说明测试样本的规则行为，不是实际新闻质量或区域语义准确率的统计。
