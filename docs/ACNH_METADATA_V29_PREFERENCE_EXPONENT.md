# MetadataCore V2.9 · 指数与 NPC 上下文

[[ACNH_METADATA_V28_PREFERENCE_CONTEXT]] · [[ACNH_METADATA_V27_VILLAGER_PREFERENCE]]

V2.8 #46562225757 通过，artifact 15445344760。原版 021E00CC..E0 六条指令验证 S0 加权 FMA，S1 从 X19+14h 加载，BL 040032E0 是 powf 导入桩 PTR_powf_04BE0128。0269B5C0 读取 CBBE9D2D (-344162D3) 原始32位进 local_e4 (+14h)，经 026B9500 传给 021DF720（至少参考道具路径）；016B158C 固定权重0/1/2，指数1。其他三个调用者反编译 local_ec=0，仍需机器码定位，不能统一套用指数。020F7150 初始化 BEA84522 三值缓存 04BB9BF8，英文 CRC 字节链 Prefer/Normal/Avoid=0/1/2；04F52F6A 八值性格缓存 04BB6A50，原版英文表 04A743A8，按索引转换，原版 gender_filter_flag 为性格编号<4。独立重建41规则指数、11枚举、417村民上下文及6机器码。名称和值待新CI复验，实机未验证；不输出完整喜爱度或概率。