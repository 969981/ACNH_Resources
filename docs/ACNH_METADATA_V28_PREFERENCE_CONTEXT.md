# MetadataCore V2.8 · 原版评分参数与服装规则

[[ACNH_METADATA_V27_VILLAGER_PREFERENCE]] · [[ACNH_METADATA_V20_PREFERENCE_WEIGHTS]]

V2.7 #46561553764 全通过，artifact 15445628682，11178道具、417村民、50625颜色矩阵、570078等级、4661226逻辑组合。

原版 021E0730/021E2FB0/021E4AC0/0269B5C0 构造评分结构，021E2300 将同一指针传入021DF720并采用累计权重随机选择。NpcEquipRule/WherearenNpcEquipRule/WherearenNpcFieldEquipRule 26/10/5行。1F401B52、79BE959D、A3DC7C4C 是三个 signed int 转 float 权重；E765B554为目标标签。CBBE9D2D 原始字段按 float 解码候选，绝不直接当作指数；反编译 local_ec=0，最终 powf 类型/寄存器传递需实际机器码验证。00A8C014从游戏日历取日期，凌晨5点前按前一日处理，委托00A8AE20的日期参数表，非简单月份切季。NPC缓存04BB9BF8（三值）和04BB6A50（八值）控制性别权重及小于4谓词，字段绑定仍待初始化证据；偏移44低字节布尔用于性别过滤。新增19个结构偏移、41条原版规则、8份C证据、重定位目标及评分器指令窗口，CSV/JSON/SQLite 中文字段说明。所有结构偏移为反编译静态证据，不代表完整ABI或实机评分。待专项验收。
