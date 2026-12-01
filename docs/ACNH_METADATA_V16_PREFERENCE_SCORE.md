# MetadataCore V1.6 · 原版道具评分与运行时数组

[[ACNH_METADATA_V15_PREFERENCE_PATTERN]]

原版 FUN_021DF720 行 222–269 比较两组颜色、270–380 比较两组 0..6 数值。配对函数权重为 0/2/2.5/3/3.5/4/5/5.5/6，保留顺序与重复。普通外观分支：A=clamp((color+2*max(style,other)+3*gender)/3-4,0,8)，最后 powf(param_2[3]*scoreA+param_2[2]*scoreB+param_2[4]*A,param_2[5])。存在提前返回、随机满分及其他条件，不能把此公式当成完整游戏行为。

DAT_05326C78 为行数界限，DAT_05326C80 为 ushort 数组指针，原版 scorer 两处按 BCSV 行序访问同一数组；0..6 检查，越界回退0。此处不能把地址当作静态枚举实体。脚本从已锁定原版 NSO 解码，检查文件映射、ADRP 附近目标偏移、精确原版候选风格标签重定位数组，并读取 DAT_04179CB8 三个 float。所有运行时绑定保持未证明；不修改六值域正式实名。CSV/JSON/SQLite 输出带中文说明。配对矩阵 2401 组合验收目标，专项 CI 待运行。

Studio 同步：原始 3 BCSV、14语言压缩包已在 resource/acnh-3.0.3 且 Blob 一致；main cd9f683bc303768a6358e6aa45b25fd7778e90b2 迁移6个历史 CSV/JSON 并新增独立解包、重建、归档流程。实际独立 MSBT 与数据库由 Studio 专项验证，不将待 CI 说成已归档。
