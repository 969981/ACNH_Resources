# MetadataCore V1.9 · 原版 AITag 与偏好子评分

[[ACNH_METADATA_V18_STYLE_METADATA]] · [[ACNH_METADATA_V17_STYLE_ARRAY]]

V1.8 #46550141540 已通过：11178 道具、417 村民、2919 子评分，artifact 15439514273。V1.7 #46549388470 通过但直接全局写入候选为0；元素 STRH 01A77904 由 R110 独立证据验证。

复用固定 PR #95 87b9e62a0b3263386f0d2f6ef87463b4aecbed54 的 R108 标签映射（历史 #45323785495 51/51）和 R128 rank_getter。R128 #45409335582 最终 Web sidecar 读取缺失失败，不宣称整套通过。新脚本独立重建，不依赖历史产物；重新验证 NSO 指令 01ACBB04/24/2C/38/E4 与 01ACBE58，原版表 04A35AE0 共51项，逐项匹配 AITag.bcsv 标签，保留 UniqueID、原始行索引、英文/日文原版字符串和人工中文说明。S/A/B/C 四组7字节分别来自 12D4D7A6/E8C448B2/FA71E75C/42CD8039，按 007B0EA4 getter 顺序先命中返回0/1/2/3，无命中返回4；不把 AITag None 标签等同于无命中。记录全部 570078 个等级、重叠位与超51位的原始填充位，不声称 rank 是好感权重。村民 A54F92FD 的值4/9/10、E2EFE82D 值9，只作为 native bit index 候选。复用本轮重新生成的 style_metadata，建立 417×11178 惰性联合视图，actual_preference 保持 NULL。CSV、双语 CSV、JSON、SQLite 逐单元格验收；本轮待 CI。未经确认的内部标签不人工制造14语言名称。

