# MetadataCore V2.1 · 原版分组转换与季节性别缓存

[[ACNH_METADATA_V20_PREFERENCE_WEIGHTS]] · [[ACNH_METADATA_V19_AITAG]]

Studio #46551853634、#46551853706、#46551853889 全通过，实际归档 resource/preference-3.0.3 commit 5ce0e38c921a6ba36661ec30053dadb79401dede。

复用 R107 的原版 C：FUN_01ACAAC0 从 AITag 字段 A8EACF70 读取 CRC，重放英文 CRC32B 字节链 uVar9/10/8/12 = Season/MinorSeries/Purpose/None，对应 0/1/2/3，写入 PTR_DAT_04BB43B8+8 指向的 ushort 数组。该 GOT 槽目标为 DAT_04CA7A18，getter 007B1100 读长度与 DAT_04CA7A20。分组 4/2/44/1。只有 MinorSeries (China/Japanese) 满足评分器参考道具 group==1 条件。AITagCategory.hshCstringRef CRC A8EACF70 为正式名称候选，非原版调试符号。

FUN_01A63910 负责描述符数组分配及清零，01A67DF8 释放。PTR_DAT_04BC0198 指向性别转换描述符（待本轮重定位验收）；01AE58B0 读取两条缓存路径，小于3；01A48BD4 也读取 DAT_05326D30。季节读取 021E0120、01A47D90 使用五值缓存 DAT_053271B0/B8。原版 ItemSeasonalityParam 五行；ItemParam Seasonality、ItemGender、NpcGender、ItemHHASeason 保留独立值域，不能未证即绑定缓存。新脚本限定初始化范围定位 GOT 地址候选、保存原始指令、原版字符串 CRC 候选、全部道具值和日历原始行。CSV、JSON、SQLite 同步中文说明。实际运行时数组元素仍未实机复验，新专项待CI。

## 首轮专项修正

#46552600709 在 `ptr(0x04bc0198)==0x05326d28` 断言失败，说明首选缓存与回退缓存不能合并。新版读取真实 relocation 目标并分别记录首选描述符、回退描述符及直接地址引用；未修改任何原版数据，未将两个性别字段强行绑定。

## V2.2 实际验收及针对性追踪

#46553548213 通过，artifact 15442146543。真实 GOT：04BB43B8 -> 04CA7A18；04BC0080 -> 05326D28；04BC0198 -> 05326D38；04BC01B0 -> 053271B0。首选及回退性别描述符相差0x10，独立。季节字段 5值原版字符串全部命中：AllYear 9047、Spring465、Summer722、Autumn476、Winter468；ItemHHASeason 六值独立（原版 Autum 拼写保留），两性别字段各三值。14个限定地址引用候选，其中 01A6FEB4/01A808D4/01A81B14 为三套缓存的重点元素初始化候选。新增固定窗口原版 STRH 候选、字段哈希 MOVZ/MOVK、UTF-8 原版标签扫描及三格式导出。邻近关系不等同数据流，仍需证实字段到具体写入。专项待CI。
