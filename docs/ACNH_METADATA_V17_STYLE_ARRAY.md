# MetadataCore V1.7 · 风格转换数组初始化

[[ACNH_METADATA_V16_PREFERENCE_SCORE]]

复核 021df720.c：local_98 来自 PTR_DAT_04bc0428 管理器按道具 ID 索引记录，不能未验证就认作 ItemParam 的行；同一 local_98 在六值域分支重复计算行索引、读取同一 DAT_05326C80 的 ushort，两个道具侧值在该静态路径相同（无记录时均为1，非法读取回退0）。村民两个参数 0xe/0xf 不等同于两个独立道具字段。配对评分矩阵是通用子算法，不代表此路径可实现任意道具双风格组合。

复用 IRC-015A 历史研究：ItemParam 164A5F24 偏移140、宽度4，名称/语义仍为候选。独立脚本对 NSO/ELF text 逐页验证，跟踪 ADRP/ADD/MOV 与 relocation-backed LDR 地址，区分直接全局读取与写入；控制流边界/寄存器覆盖停止，非全 CFG，不证明所有初始化路径。对每个命中回读历史 Ghidra 函数候选与常量上下文。CSV、JSON、SQLite 中文字段说明。CI 待验证，未修改原版字段实名。
