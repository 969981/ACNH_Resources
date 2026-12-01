# MetadataCore V2.7 · VillagerPreferenceCore V1

[[ACNH_METADATA_V26_INSTANCE_COLOR_RESOLVER]] · [[ACNH_METADATA_V24_SEASON_GENDER]] · [[ACNH_METADATA_V20_PREFERENCE_WEIGHTS]]

V2.6 #46558969749 通过，artifact 15444313907。65536参数范围、15合成用例、11178默认实例颜色；四处写入附近均有英日两个BL。基础颜色1 01A69F74/8C -> 01A6A028，基础颜色2 01A6A164/17C -> 01A6A218；通用图案1 01AB09BC/D4 -> 01AB0A58，图案2 01AB0B6C/84 -> 01AB0C18。

021E0730 从 NmlNpcParam 34EB5DC3/265EF22D 直接读 byte、限0..14、打包 local_d0，传入 021E2300，再至 021DF720 param_2[0xc]/[0xd] 与实例两个颜色读取器直接比较。数值域直接参与评分，未见 UniqueID 中间转换；村民颜色名称及完整实机行为仍保留候选。性别过滤：param_2[0xb] 低字节为0且道具Manly拒绝，非0且Womanly拒绝；Free=4；其他通过时 param_2[9] 0/1/其他 -> 6/3/0。不能直接把上下文标志等同村民生理性别或具体性格。

统一库从五个原版组件独立重建，验证源数据库哈希、原版NSO/ELF/BCSV SHA一致、道具ID和村民行及行SHA一致。物理表含11178道具、417村民、15^4=50625颜色有序评分、18性别上下文用例、570078标签等级、20季节矩阵和2919风格子评分等。惰性视图逻辑4661226组合，分列静态颜色/风格/标签候选/季节与性别输入；actual_preference NULL。未计算完整好感/服装选择概率，未证明参考道具/季节上下文及随机分支。CSV/JSON/SQLite 中文字段；专项待CI。后续须在验收后同步 Studio。
