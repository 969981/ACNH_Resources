# MetadataCore V1.5 · NPC 原版评分与通用布料

## 已确认静态证据

上一轮 #46546443334 与 #46546443339 成功。五个反编译函数明确读取 Color1/2 与两个六值域字段（016b158c、021e0730、021e2fb0、021e4ac0、0269b5c0）。颜色读 byte 并拒绝 >14，六值读 uint 并拒绝 >6；失败回退 0。021e0730 的 local_d0 = CONCAT44(uVar9,uVar13) 对应颜色对，local_c8 同样打包六值对；将 local_100 对象传入 021e2300。后者调用 021df720 对道具评分，该函数读取 param_2[0xc..0xf]，两组对分别计算匹配权重。需要 ARM64 栈槽及调用实参完整验证才能提升对应关系。六值域字段仍不强命名。

- [评分函数](../derived/3.0.3/ghidra12.2/c/f7/021df720.c)
- [读取与对象构造](../derived/3.0.3/ghidra12.2/c/07/021e0730.c)
- [选择器](../derived/3.0.3/ghidra12.2/c/23/021e2300.c)

ItemRemake FD9AF1E1 的候选名称 ItemUniqueID u16 CRC32 精确吻合（2 字节区段）；01242c70 中 -0x2650e1f 为同一字段，读取 ushort。前轮 8157 静态名称关联支持其道具引用语义。名称不是原版调试符号。

通用布料复用 ADB-130/132/133：ItemRemakeCommonPattern 220 个图案，ItemRemakeCommonPatternCategory 12 分类，限定 CRC32 连接分类和两个颜色；保留资源名与原始解析字段。原版共享改造文本独立导出，不猜测具体标签绑定。新增表纳入现有 remake-preference 输出，Windows 入口无需另加命令。待专项 CI 确认。

