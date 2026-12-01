# MetadataCore V1.6 · 原版道具评分与运行时数组

[[ACNH_METADATA_V15_PREFERENCE_PATTERN]]

原版 FUN_021DF720 行 222–269 比较两组颜色、270–380 比较两组 0..6 数值。配对函数权重为 0/2/2.5/3/3.5/4/5/5.5/6，保留顺序与重复。普通外观分支：A=clamp((color+2*max(style,other)+3*gender)/3-4,0,8)，最后 powf(param_2[3]*scoreA+param_2[2]*scoreB+param_2[4]*A,param_2[5])。存在提前返回、随机满分及其他条件，不能把此公式当成完整游戏行为。

DAT_05326C78 为行数界限，DAT_05326C80 为 ushort 数组指针，原版 scorer 两处按 BCSV 行序访问同一数组；0..6 检查，越界回退0。此处不能把地址当作静态枚举实体。脚本从已锁定原版 NSO 解码，检查文件映射、ADRP 附近目标偏移、精确原版候选风格标签重定位数组，并读取 DAT_04179CB8 三个 float。所有运行时绑定保持未证明；不修改六值域正式实名。CSV/JSON/SQLite 输出带中文说明。配对矩阵 2401 组合验收目标，专项 CI 待运行。

Studio 同步：原始 3 BCSV、14语言压缩包已在 resource/acnh-3.0.3 且 Blob 一致；main cd9f683bc303768a6358e6aa45b25fd7778e90b2 迁移6个历史 CSV/JSON 并新增独立解包、重建、归档流程。实际独立 MSBT 与数据库由 Studio 专项验证，不将待 CI 说成已归档。

## 真实验收结果

#46548109596 native-score 1/1 通过：2401 个有序配对组合、9 个权重；原版 DAT_04179CB8 浮点表 [6.0,3.0,2.0]。0x05326c78 与 0x05326c80 均不在 NSO 文件映射段，12 个有界 ADRP 偏移候选（含评分常数页）。重定位指针表 0x04a26c10：None, Simple, Gorgeous, Cool, Cute, Active, Elegant；0x04a26c18 是后六项的同一表后缀，不算独立枚举。原版字符串顺序已验证，尚未证明运行时转换表及村民字段绑定。下一阶段应追踪 0x05326c78/80 初始化写入及实际 BCSV 行到 ushort 的映射，核对 164A5F24 等道具字段消费者。

Studio #46547906288 已成功实际归档，resource/remake-3.0.3 commit 255ad866ded9233fe8719ced5518dcef336f5d41；56 MSBT、1498文本、220图案、12分类、15颜色、SQLite integrity_check 通过。artifact 15439448303。原版 3 BCSV +14 SARC.ZS 在 resource/acnh-3.0.3，历史6个 CSV/JSON 在 main。
