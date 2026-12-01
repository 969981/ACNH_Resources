# ItemResourceCore V1.4 — 历史证据统一入库
[[ITEM_RESOURCE_CORE_V13]] · [[ITEM_RESOURCE_CORE_V12]] · [[ITEM_RESOURCE_CORE_V11]]

来源固定：R14T placement CI 46346846007 artifact 15344377321；R15B height CI 46357521008 artifact 15349225816；ADB V1.0.1 variant CI 46226929970 artifact 15296530889（初次联合 CI 46544678296 使用 V1.0 旧库失败于缺失 remake_selector_channels；改用经日志验证含20896通道行的 V1.0.1，保持原断言）；V1.8 capability CI 46225521127 artifact 15294789599；V1.2 主库 15397284247；V1.3 原生域 15398721059。前四个数据库使用历史验收的 SHA256，主库原始行重新与固定 ItemParam BCSV 逐条比对。保留独立的 hist_ 表，原始约束不自动复制，显式检查关键唯一性、关联完整性、候选 SKU 关闭及运行时标志。统一视图 item_resource_unified 以原版 ID 连接静态参数、名义尺寸、家具 placement、height、8 字节实例数量模型、六种原生参数类型及变体选择器候选。原版 RideHeight 是条件支持偏移，并非所有物品的实际世界坐标。几何历史分支仍独立保留，不合并未验证代码。

FreeParam 模型继续复用原版普通数量低字节、特殊 ID 面额、未知 opaque 分类；另外独立保存 16-bit remake codec 成功路径测试向量，必须由调用者解析实例资格和参数指针。不得把全部道具 FreeParam 解释为通用数量或变体值。无游戏内存/存档写入。

原生研究从 V1.3 指针表候选进行 ADR/ADRP+ADD 反向 XREF，重新扫描16个未知字段的 MOVZ/MOVK，追踪三个已知下一层调用目标 01A900D0、01A63910、01A67DF8；输出原始字节窗口及未知字段候选原版标签，不凭标签猜字段名。尚未恢复加载器完整数据流。CI 提交时尚待验收；历史 artifact 有保留期限，缺失或哈希不符必须失败，不悄悄替换。后续可将通过验收的统一产物持久化到 Studio 资源分支。
