# MetadataCore V3.0 · 参考上衣及评分调用者

[[ACNH_METADATA_V29_PREFERENCE_EXPONENT]] · [[ACNH_METADATA_V27_VILLAGER_PREFERENCE]]

V2.9 #46563632809 全通过，artifact 15447481419。规则指数2/3/4分布1/4/36；Prefer/Normal/Avoid 115/295/7，417位村民性格转换全覆盖。

Tops u16 CRC32=870F1E29，原版行 offset66、宽2。021E0730 等原版调用者读取 ushort，失败 FFFE，构造8字节实例并调用 0277D4AC，规范化后的两个字写入评分结构+1C/+20。0277D7B4 先比较规范化道具ID，再检查特殊实例分类和byte3，不等价于简单 ID 比较。417村民301个不同的 Tops 原始ID；新工具实际按 ItemParam UniqueID 精确关联，并提取 China/Japanese 两个 MinorSeries 的静态等级，保留缺失关联，规范化字未知留NULL。不能把 InitRemakeId 自动写入参考上衣参数。

SeasonCalendar 53行20字段；原版截止月/日字段287DB05D/D5692BFF，经00A8C014凌晨5点前回退、00A8AE20按原版行与半球参数选择。全部原始记录保留，不把末尾10个1月1日行当成正常季节转换；未证明运行时有效行条件及第四参数。三个评分调用者各3个BL，限定Ghidra函数区段定位x1栈参数形成及+14指数槽重叠写入候选。仅线性扫描，不能证明所有路径最终赋值；CI待验收。CSV/JSON/SQLite 中文字段说明；仍不声称实机偏好或概率。
