# ItemResourceCore V1.3 原版加载器与历史证据复用

[[ITEM_RESOURCE_CORE_V12]] · [[ITEM_RESOURCE_CORE_V11]] · [[ACNH303_ADB017_044_ISLAND_ITEM_CAPABILITIES]]

本轮不重复猜测已恢复的原版表。复用历史 ADB V1.7 原版 NSO/ELF 重定位方法，重新从当前固定 SHA 的 NSO 解码 ItemKind 189 项中英/日域及 ItemOutfitInfo 162 项双域，逐行和原始 BCSV 比较，11,178 道具各自 join，保留原生枚举行序与原始 BCSV ID 的区别。另复核六项类型域和十一项改造属性域，不冒充 ItemParam 直接绑定。

已知锚点：01A74014/18 (5270EB75), 01A74120 -> 01A88150（英文域分支）, 01A7B568 -> 01A7B588（装备枚举数组写入）, 01AED730（Price 读取）。旧文档与 CI 46216741112、46221550290 可核对；本轮要求从原版字节独立验证。

从 ItemParam.bcsv 精确文件名 getter 的两个 RELA/RELR 指针槽，恢复前后各个槽的真实目标；按有界分支遍历记录原始指令、直接调用、字段 hash materialization 候选和先前锚点。虚表方法名称仍须通过对象身份和调用关系证明。不得把附近常量当作字段消费者。

同时遍历连续重定位字符串指针段，对 49 个具名 hash 域与 9 个未知 u32 值域进行全覆盖最短窗口候选匹配；候选不直接绑定字段。相邻数组可能连续，必须追查加载函数传入的表址和枚举数量。

产物：prior_native_domains_reverified.json、itemparam_vtable_trace.json、native_enum_pointer_candidates.json、native_domain_evidence.sqlite3（独立原生证据扩展库）、manifest.json。SQLite 只写经原版 BCSV 顺序与重定位复核的两个域，不自动推广候选。当前 91/107 实名，剩余16字段名称待研究；提交时专项 CI 尚未完成。
