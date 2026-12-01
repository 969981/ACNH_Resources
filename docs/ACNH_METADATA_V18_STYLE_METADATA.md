# MetadataCore V1.8 · 两套道具风格与静态评分库

[[ACNH_METADATA_V17_STYLE_ARRAY]] · [[ACNH_METADATA_V16_PREFERENCE_SCORE]]

复用独立研究 PR #95 的固定提交 87b9e62a0b3263386f0d2f6ef87463b4aecbed54：
- [R110 原版字段与枚举](https://github.com/969981/ACNH_Resources/blob/87b9e62a0b3263386f0d2f6ef87463b4aecbed54/derived/3.0.3/npc_event_flags/r108/R110_Gift_Native_Closure.md)
- [R111 历史验收](https://github.com/969981/ACNH_Resources/blob/87b9e62a0b3263386f0d2f6ef87463b4aecbed54/derived/3.0.3/npc_event_flags/r108/R111_Gift_Recipe_Dispatch.md)
- [R110 CI 45323785495](https://github.com/969981/ACNH_Resources/actions/runs/45323785495)

历史验收 11178/11178 第二风格静态映射。164A5F24 offset 140/u32 是 CRC 域；9BA040C2 offset144/u32 为第一风格直接数值读取器。原版正式名称均未恢复。GOT 04BC0100 -> 05326C78，写入锚点 01A77904 STRH W8,[X10,W9,SXTW #1]。英文表 04A26C10；日文表 04A26CA8。复用历史9条指令锚点，在本次固定 NSO 上重新核验并全量重建。保留两套道具编码差异、原版字段和 SHA。村民两个六值域名称绑定仍候选。021DF720 特定分支重复读第二风格值，建立 417×7 子评分（6/4/3/0），SQLite 惰性视图可关联 417×11178 逻辑配对，实际偏好保持 NULL。不是完整赠礼或实机算法。CSV/JSON/SQLite 及中文说明，原版日文/英文来自 ELF，不人工补14语言。正式原版名字、初始化实机状态、第一风格表绑定待进一步验证。本轮新 CI 尚待验收。
