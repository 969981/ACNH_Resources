# MetadataCore V2.4 · 原版季节与性别转换器

[[ACNH_METADATA_V21_ENUM_CONVERSION]] · [[ACNH_METADATA_V20_PREFERENCE_WEIGHTS]]

#46554583915 V2.3 已通过，完整 writer interval 显示 ItemGender/NpcGender 均调用 01A86D80 或 01A87210，Seasonality 调用 01A8F6C0 或 01A8FB80，按 BCSV header byte11 选择。性别 C 原版 CRC32B 字节链明确 Free/Manly/Womanly=0/1/2，日文 性別なし/男性向け/女性向け，英文 CRC ED1C6EF6/4703F09A/C25C9D4B 与 BCSV 精确匹配。季节英文及日文函数读取原版重定位表 04A32440/04A32480，按字符串表索引登记编号。原版 getter 01AE58B0 的 0xfffd < (ushort)(uVar4-3) 仅接受首选1/2；0继续读普通 ItemGender，回退值小于3返回，否则0。零 CRC 非 Free 标签 CRC，按原版未命中限界回退0。新版从固定原版 NSO、C、BCSV 独立重建，验证六个 BL、三个 GOT、原版语言选择标记，保留11178条原始及转换值、首选/回退来源、16个边界输入、20个季节评分项；全部 CSV/JSON/SQLite 中文说明及逐单元格验收。实际运行时数组未验证，季节评分输入参数0..3的真实调用绑定尚未证明。本轮专项待CI。
