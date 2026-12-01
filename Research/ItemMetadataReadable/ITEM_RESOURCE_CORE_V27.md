# ItemResourceCore V2.7 — 花卉资格Setter、Bit23与地图记录
[[ITEM_RESOURCE_CORE_V26]] · [[ITEM_RESOURCE_CORE_V25]] · [[ITEM_RESOURCE_CORE_V21]]

V2.6 corrected CI 46553670867 success, artifact 15442586795, 704 score rows/65536 expression tests. Raw score 5..225. 012168D8唯一直接score调用点，012168C4/0121691C BFI bit8 width5，前有ADD 0x100及LSR8，计数递增局部证据，完整门控待确认。
0124F928原版C证明黑玫瑰60278..80条件设置bit24；012303AC另一个候选未命名。0124F8BC花卉读取对象+E bit7（free bit23），0124D150依据0122ADE0返回bit0条件赋值bit23并清除计数及bitmap。具体水壶、天气、访客身份未证明。已定位25/32位消费或设置行为，非全部语义恢复。
012E5290调用012E5870将输入8B记录写入坐标解析出的地图单元地址（virtual+28返回offset + plVar10[1]），依次u16@0,u8@2,u8@3,u32@4，含更新通知。该链为静态地图内存记录写入证据，不是磁盘存档/实机验证。保留原版C blob、硬断言关键指令、score调用后续、两个setter及bit23条件赋值窗口、直接调用点。数据库追加bit23和四个map cell字段；262144个离线掩码保持测试目标。CI提交时待验收；工具耐久、Studio实体迁移未完成。