# MetadataCore V2.6 · InstanceColorResolver V1

[[ACNH_METADATA_V25_INSTANCE_COLOR]] · [[ACNH_METADATA_V24_SEASON_GENDER]]

#46558091004 首轮失败：有符号 count 的 0xff；c56df23 修复，#46558578095 全量通过，artifact 15444118879。15颜色/11178道具/1785关联/20896原始槽/220图案/417村民，14个地址引用。四描述符 05326CF8、05326D08、05327040、05327050，STRH 候选 01A6A028、01A6A218、01AB0A58、01AB0C18。

01A85690 英文转换，PTR_s_Orange_04BB6B30 relocation +0x60 对应 04938100；01A85C60 日文 04A17C60，二者 CRC 对应字符串索引。01AB0230 的 -0x594e5803/-0x4833327c 是 Color1/2，按 BCSV header byte11 调用两转换器，并写入 04BC0300/308。基础缓存写入区间及 BL/哈希候选单独记录，未把窗口邻近直接当完整数据流。

V1 普通有效记录路径静态模型：通道1 Body 非14 -> Base 非14 -> Fabric（模式0）或 common（模式1、能力2、索引<220），否则14。通道2 若有 Fabric count 则优先 Fabric/common，模式2或失败14；否则 Body 非14 -> Base。参数字0生成11178条候选；15个合成分支测试及65536参数字范围测试。未建模无效内存记录、实际自定义设计颜色、完整实机状态或可选SKU，不提供实际喜爱度。村民颜色枚举绑定仍待证明。CSV、双语CSV、JSON、SQLite 中文字段字典；新专项待验收。
