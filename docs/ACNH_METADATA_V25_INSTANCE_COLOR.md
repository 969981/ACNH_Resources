# MetadataCore V2.5 · 实例颜色来源与缓存

[[ACNH_METADATA_V24_SEASON_GENDER]] · [[ACNH_METADATA_V21_ENUM_CONVERSION]]

V2.4 #46556698506 全通过，artifact 15442963907；Seasonality AllYear/Spring/Summer/Autumn/Winter=0/1/2/3/4；正常记录路径最终性别 Free9981/Manly90/Womanly1107。

## 原版颜色读取

01AE3210 通道1：无记录14；有主体数量时读取低3位 Body，越界归零，查 ItemRemake 对应 byte。非14返回；14继续基础颜色缓存 04BC0028；基础非14直接返回；基础14再尝试布料。布料模式1要求 01AFEE38 成功（能力2 CommonAndMyDesign、索引<220），读通用图案缓存 04BC0300；模式0读 Fabric 对应槽，其他模式返回14。具体无效记录与字段读取有0/14两种回退，不简化为一律None。

01AE3BC0 通道2：先检查 Fabric count；存在时模式1进入图案缓存 04BC0308，失败可直接返回14；模式2直接14；模式0读取 Fabric byte。无 Fabric count 才检查主体颜色槽、基础缓存 04BC0030。不能把两个 getter 的优先级统一。01AE3A80 提取 bits5..12，并按模式约束范围；bits3..4 原值3归0。01AFEE38 仅能力2、模式1、索引<220 成功。原版模式能力2来自历史 ADB-130。未证明实际实例许可，不生成 SKU。

## 重建

固定原版 ItemColor 英/日指针表 04938100/04A17C60，实际匹配行序而非 ID；基础字段及图案字段 CRC 精确关联名称，运行时缓存映射保留候选。复验 32 个原版改造颜色字段选择器和物理偏移，20,896对原始槽、8,157有效槽、1,785改造关联道具、220图案、417村民双编号候选。新增四套 GOT 描述符重定位和原版限定初始化地址引用，STRH 仅邻近候选。CSV/JSON/SQLite 及中文字典，尚待专项验收，未证明完整实例运行时颜色或评分。

## V2.5 首轮修复

#46558091004 失败于 count 对无符号低字节的断言。复用已验收 resource_upgrade_remake_preference.count 的原版 signed char 规则；0xff 是 -1，返回0；保留其他范围断言。重新验收，不声称新库已经生成。
