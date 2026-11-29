---
title: ACNH 3.0.3 道具岛拾取、背包资格与派送研究 ADB-017~044
tags: [ACNH, ItemKind, ItemParam, Pickup, TreasureIsland, ItemCapabilityCore]
updated: 2026-11-28
status: source-audit-native-static-partial
runtime_verified: false
---

# 道具岛拾取与派送资格（ADB-017～044）

[[00-Home]] · [[ACNH303_SPECIAL_ITEM_CAPABILITY_RESEARCH]] · [[ACNH303_R84_RUNTIME_ITEM_RESTRICTIONS_EVIDENCE]] · [[23-Web-14Locale-Item-Villager-Export]]

## 1. 目标和证据基线

派送候选以有效背包道具为主，不以原版菜单是否允许丢放为门槛。普通丢放、地图存在、拾取入包、离岛保存和商品政策是独立行为。CanSetItem 为静态候选，而不是背包合法性或捡拾成功的充分条件。CanPut=false 不排除鱼、昆虫、海洋生物和植株。未知不等于禁止，也不自动上架。

本轮通过 GitHub 读取仓库基线 3a09c2da58612560433f9b2b3a97ee3c1aa4fe5b 的已解码 CSV、元数据、R74/R84/R82 文档和现有 Ghidra C/原版 CI 研究记录。重新统计完整 189 行 ItemKind CSV；未重新解码 ROM、未下载新 ELF CI artifact、未执行实际游戏、未生成全量新数据库。以下 Git blob 为来源身份，不冒充 SHA256。

|来源|路径/身份|
|---|---|
|原版 BCSV|e10617820db06889e1638499478da0de_NCA/1/Bcsv/ItemKind.bcsv、ItemParam.bcsv、ItemFilter.bcsv、ItemAct.bcsv|
|ItemKind 解码 CSV|[ItemKind.csv](../UnPack/1/Bcsv/ItemKind.csv) blob bee0408c96266c5b21f27d43bfe9d44a598aad7c|
|结构元数据|[ItemKind.json](../UnPack/1/Bcsv/ItemKind.json) blob 6a265de30eafb474ade9172a5d7a9b16315f5d44；VSCB, 189×152 bytes, 31 hash 列|
|原版 ItemParam|R84/网页导出记录 SHA256 9f31230158ab9ace881fe6e5c64579e206f5318646d8d77d8ac7c197abed3609；11178 ID、107 hash 字段、548 bytes/row；本轮未复算|
|R74 关联统计|[r74 JSON](../assets/evidence/rom-database/r74-original-item-npc-stack-schema.json) blob 6bc825b87c739f4820e7d09c58b2e871d8857d60|
|已有原版 CI|[45343034553](https://github.com/969981/ACNH_Resources/actions/runs/45343034553)、[46092064868](https://github.com/969981/ACNH_Resources/actions/runs/46092064868)；历史研究文档记载的验收，非本轮重跑|

原版字节复核沿用 R74/R84 工具。地址以下均为 Ghidra VA，Main RVA=VA-0x100000。证据层：ROM_STATIC、NATIVE_STATIC、ELF_BYTE_VERIFIED、USER_OBSERVED、RUNTIME_VERIFIED；单条行为必须有独立 evidence_id。

## 2. 原版 ItemKind 实际复核

|字段|CRC32|类型|行内 offset|
|---|---|---|---|
|UniqueID|54706054|u16|0x20|
|Label|87BF00E8|string32|0x35|
|MultiHoldMaxNum|4C9BA961|s16|0x1C|
|CanSetItem|49129B27|u8|0x30|
|CanPut|5D389FBF|u8|0x29|
|CanFtr|90BC0855|u8|0x24|
|CantTakeOver|C37A683C|u8|0x33|

本轮读取 189 个唯一 label；按 CanSetItem/CanPut/CantTakeOver 分组：

|SetItem|Put|TakeOver restriction|Kind count|
|---:|---:|---:|---:|
|1|1|0|125|
|1|0|0|19|
|1|0|1|10|
|1|1|1|2|
|0|1|0|3|
|0|0|0|30|

156 类 CanSetItem=1，130 类 CanPut=1，29 类 SetItem=1 且 Put=0。分类计数不能当成物品 ID 数。

|label|UniqueID|SetItem|Put|CantTakeOver|CanFtr|stack s16|
|---|---:|---:|---:|---:|---:|---:|
|Ftr|5|1|1|0|1|0|
|Fish|39|1|0|0|1|0|
|Insect|36|1|0|0|1|0|
|DiveFish|40|1|0|0|1|0|
|ShellFish|181|1|0|0|0|0|
|Tree|161|1|0|0|0|0|
|Bush|163|1|0|0|0|0|
|FlowerBud|167|1|0|0|0|0|
|Flower|64|1|1|0|1|10|
|Fruit|51|1|1|0|0|10|
|Ore|66|1|1|0|0|30|
|CookingMaterial|296|1|1|0|0|50|
|Turnip|57|1|1|0|0|-1|
|Money|2|1|1|0|0|-1|
|HousePost|93|1|0|1|1|0|
|LostQuest|78|1|0|1|0|0|
|ShopTorso|277|1|0|0|1|0|
|DummyWrapping|211|1|1|0|0|0|
|DummyFtr|206|0|0|0|1|0|

ShopTorso/DummyWrapping 说明不应把 SetItem=1 直接升级为可派送。Dummy 名称也不是完整禁止判据。

堆叠 s16 分布：0:142 类，3:1，5:2，10:31，30:6，50:4，99:1，-1:2。0 的单件解释为工具兼容候选，-1 为特殊值，不输出 65535 或未经验证的 10。

### ItemParam 映射缺口

R74 原始统计 6076 精确、5102 非精确（25 个细类）；现有网页导出进一步将 5050 标记为父类前缀候选，52 为未知（8 个 UnitIcon_Flw* 花卉细类）。这不是 5102 条无效道具。不能未经原版转换函数证明将候选父类 flags 继承为确定值。优先恢复 Ftr_、Top_、Onepiece_、Bottoms_、Shoes_ 和 UnitIcon_Flw* 的原版映射。

## 3. 现有原版调用证据与下一批目标

### 普通丢放与获取分离

- [01B12E40](../derived/3.0.3/ghidra12.2/c/2e/01b12e40.c) 行为分派 case 0/1 为 CanSetItem，case 5 为 CanPut。
- [01B045F0](../derived/3.0.3/ghidra12.2/c/45/01b045f0.c)、[01B04850](../derived/3.0.3/ghidra12.2/c/48/01b04850.c) 读取 CanPut；0277E688 → 0317E7E0 添加 PutUnitIcon 命令30，但有额外条件。
- [01B14730](../derived/3.0.3/ghidra12.2/c/47/01b14730.c) 读取 CanSetItem；0277E788、0277E8B4 两分区检查该 Getter。
- [0242E2CC](../derived/3.0.3/ghidra12.2/c/e2/0242e2cc.c) Player_GetDemo/Get_Pickup → [016E49E4](../derived/3.0.3/ghidra12.2/c/49/016e49e4.c) 8-byte 转换 → [026738B0](../derived/3.0.3/ghidra12.2/c/38/026738b0.c) → [02673A50](../derived/3.0.3/ghidra12.2/c/3a/02673a50.c) → [027FAA50](../derived/3.0.3/ghidra12.2/c/aa/027faa50.c) 背包写入/堆叠路径。
- 本轮重新读取 016E49E4，确认独立复制 u16、两个 u8、u32，并在目录验证及转换后存在返回路径；不能将地图记录的状态位直接视为背包状态。
- 0232697C 具有身份/场景检查及特殊分流，025579BC 对它的 bit0 反向处理；不将 0232697C 命名成单一 CanPickup。
- 待追：输入 Y → 场景对象命中 → 访客权限 → 实例转换 → 背包写入 → 地图移除 → 同步提交。已有获取链不等同完整资格链。
- 地图记录的掉落、摆放、埋藏、包装及扩展格子分别测试；外部工具约定不能当原版 3.0.3 已验证位定义。空记录 0xFFFE 已见原版分支，其他哨兵与边界需原版确认。读取扫描器应去重扩展格、记录层级及激活状态。

### 离岛与保存不是单个 CantTakeOver

既有专项第四轮 CI 文档已闭合静态链：cHostStartSave 01DE5EEC / cVisitStartSave 01DE645C → 028BD090 → 028BCB18，参数 manager+2078 最低位，且 sync+70==0 才进入回调；后者在条件满足后可进入 02818BC0 → 02813DF0 → 0277C210 → 01B04F00（读取 CantTakeOver）。普通联机是否经过该过滤、对象及条件是否满足、结果是否保存仍待证。不能断言 CantTakeOver 仅针对搬家，也不能把它简单当所有访客离岛禁令。

下一批复用已有 [XREF 工具](../Scripts/acnh303_item_capability_xrefs.py) 与 [工作流](../.github/workflows/acnh303-item-capability-xrefs.yml)。优先验收既有第五轮 save_mode_focus.json，再补拾取输入、实际 Field 移除与访客角色。原版文件、生产机器人保持不变。

## 4. ADB-017～044 统一任务台账

|ID|优先级|任务|当前证据/状态|验收|
|---|---|---|---|---|
|017|P0|ItemKind 完整解析|CSV结构复核|189 行、字段字节校验、未知 hash 保留|
|018|P0|ItemParam 映射|6076精确/5050候选/52未知|每个 ID 有关联等级；原版父类转换证据|
|019|P0|CanPut 消费|已有原版字节证据|菜单与最终地面写入分离|
|020|P0|Y 拾取|获取链部分|输入到事务的完整 CFG|
|021|P0|访客权限|待验证|host/visitor/best friend 分流|
|022|P0|FieldItem|部分结构候选|层、激活、占位、真实对象验证|
|023|P0|生物掉落|静态正候选|鱼/昆虫/海洋生物各代表项的拾取和返岛保存|
|024|P0|植株|静态正候选|种子/花朵/植株/树/灌木参数及行为|
|025|P1|特殊任务和内部|候选|逐类拒绝原因及保留异常|
|026|P1|包装|待验证|相同 ID 包装/未包装与参数保留对照|
|027|P1|联动/DLC|待验证|来源、购买解锁、接收、使用分别记录|
|028|P0|离岛保存|同步回调部分闭合|正常离岛、回滚、重新读档分别验证|
|029|P0|岛库存扫描|待实现|双层、激活、扩展格去重、不可到达另标|
|030|P0|道具行为矩阵|待生成|11178 ID、未知保留 NULL|
|031|P0|实机报告|未进行|同版本 Build ID、授权本地测试、可重放记录|
|032|P0|网站/机器人接入|待实施|按 ID 关联、兼容现有 v2、业务策略独立|
|033|P0|背包资格|CanSetItem Getter 部分证实|目录与分区完整校验|
|034|P0|ItemKind 分类|同017/018|复用结果，不重复造表|
|035|P0|地图生成语义|同019/022|区分地图态和背包态|
|036|P0|访客Y拾取|同020/021|角色路径与真实背包变化|
|037|P0|包装限制|同026|正负样本和异常原因|
|038|P0|内部及危险项|同025|逐项证据，不按名称全禁|
|039|P0|最大堆叠|189类 s16 分布复核|特殊值及原版数量消费|
|040|P0|FreeParam|8字节复制已确认|分类参数解释、范围、变体、配方|
|041|P1|任务派送|同025|受限场景及离岛结果|
|042|P0|返岛保留|同028|正常离岛/保存/重载|
|043|P0|11178行为矩阵|同030|完整覆盖、不伪造实测|
|044|P0|网站商品数据库|同032|候选/已验证/禁止区分；生成独立导出|

## 5. 数据库与网站发布契约（设计，未实施）

- item_identity：沿用 v2 的 id、kind_raw、base_kind、base_kind_evidence。
- item_kind_rule：189 行，全部原始哈希、flag、原始 s16、来源。
- item_capability：item_id + game_version + capability + context_id；result 可空，evidence_id；能力包括 inventory, native_drop, native_place, field_dropped, visitor_pickup, take_home, safe_wrap, discard, storage, stack。
- item_observation：build_id、item_id、原始8字节及转换后8字节、角色、场景、包装、背包容量、结果、地图移除、正常离岛和重新载入、trace SHA256。
- item_delivery_policy：candidate / review / enabled / blocked；reason、evidence_id、policy_version。静态资格为 candidate，未知为 review，不将任何类别直接定为实机成功。
- item_business_category：原版类别与业务一级/二级分类独立；DLC、三丽鸥、马力欧、季节、活动作为多对多标签。区分来源与领取权限。
- 产物规划：item_capabilities_v1.json、item_delivery_catalog_v1.json、acnh_item_behavior.sqlite3、manifest.json；按 ID 与现有 items_core_v2.json、语言分片连接，不覆盖旧商城。
- 商品上架条件：有受支持的具体实例参数、拾取与返岛保存的正证据（可采用有原版等价类证据的覆盖方式），无明确危险条件。测试环境对未知保持待验证，不直接进入生产订单。

建议先用分层样本矩阵验证普通家具、生物、植株、任务/包装、联动/DLC、内部对象；角色/场景/正常离岛及重新读档为独立维度。满包失败不能当道具不合法。所有测试必须使用获授权的环境，保留备份；不以强制写入成功代替真正拾取或保存。

## 6. 本轮统计复现

在默认分支实际 checkout 后执行下列仅只读 CSV 审计；无外部依赖。该片段用于复现本轮 GitHub CSV 统计，本轮未在 CI 执行 Python。

```python
import csv, collections, hashlib
from pathlib import Path
p = Path("UnPack/1/Bcsv/ItemKind.csv")
with p.open(encoding="utf-8-sig", newline="") as f:
    rows = list(csv.DictReader(f))
assert len(rows) == len({r["hash_87BF00E8"] for r in rows}) == 189
def s16(v):
    n = int(v)
    assert 0 <= n <= 65535
    return n - 65536 if n >= 32768 else n
flags = ("hash_49129B27", "hash_5D389FBF", "hash_C37A683C")
assert all(r[k] in ("0", "1") for r in rows for k in flags)
print("sha256", hashlib.sha256(p.read_bytes()).hexdigest())
print("flags", collections.Counter(tuple(int(r[k]) for k in flags) for r in rows))
print("stack", collections.Counter(s16(r["hash_4C9BA961"]) for r in rows))
```

原版行为仍处于部分静态证据阶段；本轮没有重跑历史 CI、没有实机拾取记录、没有更改原版资源、网站或机器人。下一阶段先验收已有 save_mode_focus，再闭合 Y 输入/拾取、Field 移除以及 25 个 ItemKind 细类映射。


## 7. 第二轮：全量静态资格、原版索引消费者、ItemCapabilityCore V1 实现

2026-11-28。实际重新读取 R74 全量 CSV（blob 01889b01d0087759c7f85720c6d710fb8d3cd6ad）和 ItemKind.csv（blob bee0408c96266c5b21f27d43bfe9d44a598aad7c），CSV 解析、ID 去重和精确 label join 全部 11178 行。不是新实机报告。

|CanSetItem/CanPut/CantTakeOver|item count|
|---|---:|
|1/1/0|4987|
|1/0/0|548|
|1/0/1|64|
|1/1/1|4|
|0/0/0|454|
|0/1/0|19|
|未证明类别转换|5102|

5603 个精确关联道具具备静态 SetItem 正候选；473 个静态值为0；5102 未知。548 个 1/0/0 中 Fish80、Insect80、DiveFish40、FlowerBud184、Tree50、Bush39、其余75。不是 5603 个已确认商品。

### 7.1 细分类转换的真正消费者

|候选父类|原版子类数量|item 数量|证据|
|---|---:|---:|---|
|Ftr|5|1376|前缀候选|
|Tops|3|1330|前缀候选|
|OnePiece|4|1071|前缀候选|
|Bottoms|3|765|前缀候选|
|Shoes|2|508|前缀候选|
|UnitIcon_Flw*|8|52|未知|
|合计|25|5102|原版映射尚未闭合|

8 个花类通过真实内部名可关联品种但不能推断其行为类别：Cosmos6、Tulip7、Pansy6、Rose8、Lily6、Anemone6、Hyacinth7、Mum6。示例 2304 FlwCosmosRed、2931 FlwRoseWhite、5175 FlwMumGreen。不能因名称包含 Flw 自动套用 Flower 或 FlowerBud。

重新读取 [01B14730](../derived/3.0.3/ghidra12.2/c/47/01b14730.c)（blob 3f80f8540d94c5cd4fdc90fdbc3a85ec2d71418e）：
- param_1+10 为空时类别索引 0xBC；非空时依据原版 BCSV 行头回指、记录大小和行首地址求行序号，再查 PTR_DAT_04BC00C8 处 count 及 +8 指针的 u16 映射，限制 <0xBD（189）；失败有类别0回退。与 CSV 行号相等、类别 UniqueID 或 label 字符串映射都尚未证明。
- 依据 DAT_0532A778 的 +1C0 状态选择直接 BCSV / 缓存行指针路径，含行有效性门控。
- 字段查找哈希 49129B27，缓存 PTR_DAT_04BBFEB8+5C；缺失字段与无效行可返回 false。不能简化为只读 ItemKind CSV 字节。
- 0232697C 另用 DAT_05326EC0/05326EC8 的 u16 表；是否与 04BC00C8 为别名尚待原版重定位验证。下一阶段直接找这两组数组的分配、写入者和来源，而不是继续按字符串猜测。

### 7.2 背包与 Field 转换

[0277E788](../derived/3.0.3/ghidra12.2/c/e7/0277e788.c)（4dfc633c219bdf53257ab889d719607697bab82d）、[0277E8B4](../derived/3.0.3/ghidra12.2/c/e8/0277e8b4.c)（6e8ff297babe59027a18bd08ee0d8c86d4bb9dac）分别在目录校验后构造 8-byte 记录上下文并调用 01B14730；0xFFFE 空记录直接返回1，因此这两个函数的 true 不能直接等于可发货物品。文本索引另找到 0277E9E0 调用 01B14730 后进行额外条件判断。待原始 B/BL 以及间接引用扫描。

[016E49E4](../derived/3.0.3/ghidra12.2/c/49/016e49e4.c)（b39926808aa48accb427fc7322d1d3c0109dc4be）复制 u16/u8/u8/u32，调用 [0277E56C](../derived/3.0.3/ghidra12.2/c/e5/0277e56c.c)（02f15445ea1a17f97f2f57692f821fdc9afb0ca4），再次验证转换后目录；失败使用 PTR_DAT_04BB37E0 默认记录。0277E56C 存在两条目录路径：
- [0124C1E8](../derived/3.0.3/ghidra12.2/c/c1/0124c1e8.c)（f5bfc7868127ae7cf046c320acb9db8a5542cf8c）带 param_2 & 1；内含 0124C4C0/0124C70C、类别 0x21/0x22、特殊结果 0x8A5。目标 ID 语义待验证。
- [01B09000](../derived/3.0.3/ghidra12.2/c/90/01b09000.c)（e03ff1d09b355e63896070df6f755d2e80d8af6d）含第一 u32 AND 0xFFDFFFFF（清 bit21，即记录 byte+2 的 bit5）与后四字节 AND 0xFFFEFFFF 的条件路径；不能把所有分支简化为统一清位操作。包装、特殊物品及转换前后 ID/参数需分别确认。

### 7.3 访客资格与堆叠

[0232697C](../derived/3.0.3/ghidra12.2/c/69/0232697c.c)（9ca51194b7d2f9202215829a4bb960d811957256）先经过 016E6498、场景位、玩家索引（>7规范为0xFF）、016E49E4、0277E788，后经类别0x86特殊路径0267BA70或02677890。失败路径返回1；[025579BC](../derived/3.0.3/ghidra12.2/c/79/025579bc.c)（df2b9208bd569844590ec4e32080e920e15c2f12）反向消费 bit0，并对无效目录/40槽容量另行判断。尚未确认最终输入动作、玩家角色身份来源及场景全部条件；不能把返回1称作成功捡拾。

[01AF0020](../derived/3.0.3/ghidra12.2/c/00/01af0020.c)（e962dfd528ba5223e6b18f05052c08a0c32bec77）消费 MultiHoldMaxNum 及额外分支；[01AF02D0](../derived/3.0.3/ghidra12.2/c/02/01af02d0.c)（741c21c7605fea9dcd23928fd81d02290d180832）先调用 01AF0020，否返回1；否则计算 (u16 at context+0xC +1)&0xFF，再与类别 s16 上限比较，超出返回1。这里 context+0xC 为包装上下文中的偏移，需独立核实实际 8-byte FreeParam 位置，不把它直接描述为所有记录的计数。负值 Money/Turnip 必须追踪特殊路径。未证包装语义与所有 FreeParam 变体。

### 7.4 已提交的可执行实现及 CI

- [ItemCapabilityCore 生成器](../Scripts/acnh303_item_capability_core.py)，commit a2503ec3c0263da3f2ca12cb05e82ee2f16385f4：标准库 Python；检查原版 BCSV 记录与解码 CSV 的 ID、label、kind、name、堆叠值、18 flags，保存逐行 SHA256；全量 SQLite（source、kind、identity、capability、policy、observation）、JSON 和 manifest。精确静态字段与候选类别独立；全部运行时行为保持 null，enabled=0；CanPut=0 不是排除条件。实际全量生成需 CI 验收。
- [构建工作流](../.github/workflows/acnh303-item-capability-core.yml)，commit 1acd9cf316efcf7ffe6feffc01584f32db26dbf2；输出 artifact acnh303-item-capability-core-v1。运行 python Scripts/acnh303_item_capability_core.py --selftest 及 python Scripts/acnh303_item_capability_core.py --root . --out artifacts/item-capability-core。
- [原版分类与拾取专项 XREF](../Scripts/acnh303_adb_native_xrefs.py)，commit 54d6e76b63125c562ef0aeec523b539e75ac85e7：复用 R100 原版 NSO/ELF text 逐页比对；18 个函数 B/BL，3 个分类全局及重定位别名，ADR/ADRP ADD/LDR/STR 窗口。只输出候选，不把窗口中的 STR 或线性地址形成当完整数据流。
- [原版专项工作流](../.github/workflows/acnh303-adb-native-xrefs.yml)，commit 0da25841e523430e87f04c650b16f876d6257845，输出 adb_native_xrefs.json / adb_native_summary.json。两条 CI 均设 push 与手动触发；本轮未获取成功产物，不宣称新 SQLite 已实际生成或 ELF 新扫描成功。
- 后续验收：核对两个工作流真实运行及 artifact SHA；先恢复原版索引表生产者，闭合 25 个细类，再进行访客权限、Field 原子移除、特殊包装及同步存档。未修改原版 ROM、现有 v2 导出或生产派送代码。


## 8. 第三轮：ItemKind CRC32 全量闭合、特殊数量模型及拾取容量条件（2026-11-28）

实际读取完整 ItemParam.csv（Git blob 00592e4add3f85c0c6518d2eb6864b93b1fd8efd，11178行×107 hash字段）与 ItemKind.csv（bee0408c96266c5b21f27d43bfe9d44a598aad7c，189类）。通过逐列比对发现：

```python
kind_index = {zlib.crc32(k["hash_87BF00E8"].encode("utf-8")) & 0xffffffff: k for k in kinds}
assert len(kind_index) == 189
rule = kind_index[int(item["hash_5270EB75"])]
```

hash_5270EB75 为原版 ItemParam 行内 offset 112、宽4的数值字段；实际官方字段名仍待恢复，不把自定义别名冒充 Nintendo 字段名。hash_FC275E86 是细粒度字符串，不能当唯一行为类别。189个 Label 的 CRC32 无冲突；全部11178个 ID 命中；6076条已有精确字符串关联全部与 CRC32 一致；另外5102条恢复，0未匹配，实际使用186个原版类别（未使用 None、SubToolEat、XmasDeco）。本轮已经对完整 CSV 做实际计算，不是把历史候选当证实；新的原始 BCSV 字节逐条核验 CI 尚未验收，运行时映射表生产者尚未闭合。

### 8.1 25个原版细类映射（全部由 CRC32 数据关联恢复）

|细分类|原版规则关联|数量|
|---|---|---:|
|Ftr_1x1_Floor|Ftr|857|
|Ftr_2x2_Floor|Ftr|115|
|Ftr_2x1_Floor|Ftr|275|
|Ftr_2x1_Bed|Ftr|31|
|Ftr_1x1_Chair|Ftr|98|
|Top_Short|Tops445 / TopsDefault1|446|
|Top_Middle|Tops|561|
|Top_Long|Tops|323|
|Onepiece_Long|OnePiece522 / MarineSuit9|531|
|Onepiece_Dress|OnePiece|49|
|Onepiece_Middle|OnePiece|432|
|Onepiece_Short|OnePiece|59|
|Bottoms_Middle|Bottoms|271|
|Bottoms_Long|Bottoms429 / BottomsDefault1|430|
|Bottoms_Short|Bottoms|64|
|Shoes_Boots|Shoes|310|
|Shoes_Pumps|Shoes|198|
|UnitIcon_FlwCosmos|Flower|6|
|UnitIcon_FlwTulip|Flower|7|
|UnitIcon_FlwPansy|Flower|6|
|UnitIcon_FlwRose|Flower|8|
|UnitIcon_FlwLily|Flower|6|
|UnitIcon_FlwAnemone|Flower|6|
|UnitIcon_FlwHyacinth|Flower|7|
|UnitIcon_FlwMum|Flower|6|

9个 MarineSuit ID：12970、12981、12986、13098–13103；其原版 CRC32=947132273。普通 OnePiece CRC32=1426486595。2302、2303分别为 TopsDefault、BottomsDefault，原版 SetItem=0、Put=0，修正旧前缀假设。1323 FtrLampLeaf 对应 Ftr，旧网站未收录。8个花卉细类共52条全部关联 Flower（CRC32=2692465900），不是 FlowerBud；加上原已精确关联的2963 FlwRoseGold 合计53个 Flower，原版静态 stack=10、CanSetItem=1、CanPut=1、CantTakeOver=0。ItemUnitIcon.csv 中8个花种的 label 与花瓣图标（另有金玫瑰）提供独立的图标上下文旁证，不直接当拾取证据。

### 8.2 最新全量行为规则统计（替代前文候选计数）

|CanSetItem/CanPut/CantTakeOver|数量|
|---|---:|
|1/1/0|10087|
|1/0/0|548|
|1/0/1|64|
|1/1/1|4|
|0/0/0|456|
|0/1/0|19|

10703个 CanSetItem=1，其中10635个 CantTakeOver=0，68个 CantTakeOver=1；475个 CanSetItem=0；未知类别0。10635仅静态研究集合（含特殊面额和其他须审核对象），非正式商城可派送数。CanPut=0且SetItem=1且CantTakeOver=0的548个数量不变；不把它们当实机通过。

原版堆叠 s16：0=10808，3=4，5=2，10=183，30=26，50=36，99=1，-1=118；未知0。0仍为单件候选，正数为类别静态容量，实例包装、参数及实际行为独立验证。

### 8.3 118个特殊面额记录

108个 Money（ID2105–2212，100至99000铃钱）、10个 Turnip（ID2632–2641，10至100棵，每10棵一个ID）；实际完整名称和数值逐项比较，与原版 hash_718B024D（已在 R103 复核为 CRC32("Price s32")）全部相等。Price 字段是价格/价值字段，不称为通用 FreeParam 数量。它与原始内部名一起提供面额旁证。
- 01AF0020 C 读取 s16 MultiHoldMaxNum，小于2直接走 false；01AF02D0 在该普通堆叠资格为false时返回1。所以 -1 绝不能替代普通堆叠10。
- ItemKind 第89行 Turnip：01AEDD20（blob 6aec385c2f1b6bb9d861a0cd50e5fa88ef477c62）对索引0x59读取Price；01AF0964（411d820b7904078abd5cd2f113f427cf3c117ecd）读同字段再乘调用参数。说明 Turnip 特殊数值消费，尚未证全部数量组合/拆分与 FreeParam。
- ItemKind 第134行 Money：0232697C 在类别0x86时且 mode!=1分流至0267BA70；其进一步调用027FE840（45ce690b0b1e892c8b37cf5ad87bf72b01476795），后者读取01AED730价值、99999常量及背包状态，说明独立钱币/容量分支，具体钱包与背包规则需新原始指令及调用边确认。
- 数据库新增 quantity_model=denomination_item_id、nominal_amount、nominal_unit；max_stack、FreeParam运行时语义保持NULL，独立于普通物品堆叠。策略保持review，不直接上架。订购的面额和订单所需记录数量分别建模。

### 8.4 548个特殊掉落与玩家背包容量

重新读取02677890（blob 0e3fd74ea5c29c3dba4e6e9fd03420feea565d8f）、0267BA70（6bada513ae8d15d838b943b27b054971590a5cde）、02677C70（6f787eeb88b5f4159666bec084ad92e1bac17ea1）：
- 以玩家索引<8、02582D8C返回索引<8、记录stride0x13F0的+13D4/+13D6门控及 player+194B0 的资源选择；当前不能命名为 host、visitor 或 best friend 单一判断。
- 02677890 有两组资源路径：02805B60→02806344 和 027FC440。后者（ddb064047e94949c45fafb5b4c2c4a26110573ca）读取普通堆叠资格、兼容性与剩余容量；02806344（be231be514080c0325152f20fdeb48a118058d7c）比较重复记录、数量与剩余容量。
- 02677C70 明确分别扫描两组最多20槽，8字节步长，空ID=0xFFFE，第二组返回索引+20。025579BC 有单独容量与反向返回位路径，必须结合调用者理解，不以返回值单独宣称成功捡拾。
- 0277E9E0（eba2d36e5e25b68e22a05e7a7f3fae0f915c2fd3）在 CanSetItem 成立后再调用01B14990。继续追此 Getter 与实际地图移除及访客同步链。
- 548条具体 ID 已纳入静态证据清单，实际拾取、离岛保存字段全部NULL。原版输入、地图对象状态与正常退出事务仍未实机验证。

### 8.5 实际提交、验收边界

- [ItemCapabilityCore V1.1](../Scripts/acnh303_item_capability_core.py)，commit 17a7e02a8eff36ddfb13d10a8be00c678998d5ea：用真实 CRC32 关联替代前缀；CI对原始 BCSV 字段字节、189类无冲突、11178唯一ID、6076交叉一致、5102恢复、52花朵、118面额、最新flags及stack统计设置断言。新增 item_kind_subtype_mapping.json、item_special_denominations.json 及SQLite字段。所有runtime字段维持NULL。
- [原版 XREF 扩展](../Scripts/acnh303_adb_native_xrefs.py)，commit cabf381d369304635c66a903b3b6ecf00e51d260：增加 hash_5270EB75 MOVZ/MOVK同寄存器候选、12个附加函数，检查原版 NSO/ELF 一致性。扫描窗口仍不是完整数据流。
- [本轮已实际生成的静态审计证据](../assets/evidence/rom-database/adb-crc32-static-audit-v1.json)，commit 11c65b68f5789c078bfb3f70a21417756790987d：189类别/186使用、全部25细类、全量flags及stack计数、118面额记录、548条特殊掉落记录。来源为完整 Git CSV（不是本轮新原始字节CI产物），raw_bcsv_byte_verification_in_this_run=false、runtime_verified=false。
- 已有历史原版文档 29-PutUnitIcon物品资格与放置结果边界明确 GOT 04BC00C8 RELR→05326EC0（已闭合别名），05326EC8为其+8，修正此前将二者作为独立表的保守表述。后续重点在动态数组实际初始化及写入。
- 未修改原版资源、现有 v2 网站导出、生产机器人；新 CI 尚未获得可确认运行编号或产物，不能宣称新SQLite已实际构建通过。下一轮先验收 V1.1 CI，再集中恢复548特殊实例的场景/访客/拾取/保存闭环及面额的拆分和合并。


## 9. 第四轮：V1.1 CI 验收与原版容量消费者复核（2026-11-28）

本轮直接读取 GitHub Actions 的实际 job steps、完整日志及 artifact metadata，非依据工作流配置推定。以下验收替代前文“尚未取得 CI 产物”的历史状态。

|工作流|实际运行|结论|Artifact|
|---|---|---|---|
|ItemCapabilityCore V1.1|[46158985091](https://github.com/969981/ACNH_Resources/actions/runs/46158985091)，17a7e02|success；Python 编译、自测、完整原始 BCSV 核验、SQLite 生成及上传均通过|[15269255776](https://github.com/969981/ACNH_Resources/actions/runs/46158985091/artifacts/15269255776)，1933536 bytes|
|ADB native XREF|[46159022145](https://github.com/969981/ACNH_Resources/actions/runs/46159022145)，cabf381|success；原版静态扫描及上传通过|[15268303126](https://github.com/969981/ACNH_Resources/actions/runs/46159022145/artifacts/15268303126)，2516247 bytes|

日志中的 manifest：11178 ID、189 类、186 使用、6076 精确及5102 CRC32 恢复、0未关联；candidate=10486、review=692、enabled=0；runtime_verified=false、全部运行时能力字段为NULL。源 BCSV SHA256：ItemKind=5c0f6c574422ddd71e26d7fcc5b8ec80305c606d8f7d4216ea3d2a74f28ce9df，ItemParam=9f31230158ab9ace881fe6e5c64579e206f5318646d8d77d8ac7c197abed3609。SQLite SHA256=cbc942968d0b8d81b3f5f39e08a3d60e375d92c97460b3367b0127d75c2556c7；ZIP SHA256=4b56ceba3c60489aa9b001a205abdba795e0c5f5785269bc0157ddfd917fcbe2。XREF ZIP SHA256=84a32fc6d715bab1a6454a4b058f59c7e13d411ec653a28a7a5b2b8c6dfc8ab6。日志与 artifact metadata 一致；本轮未独立解包 ZIP 或重新运行 SQLite 查询，完整性、外键与运行时 NULL 断言由已成功的生成器执行。

XREF 实际 summary：address_candidates=1868、direct_branches=14544、kind_hash_materialization_candidates=1、direct_store_candidates=0；Build ID ff1d1c05670db6021c85b624a710b96300000000000000000000000000000000。唯一 hash 物化候选仍需函数级数据流核实，零直接写候选不代表没有间接写入者。

### 9.1 ADB-072～075 静态消费者增量

- [01B14990](../derived/3.0.3/ghidra12.2/c/49/01b14990.c) 读取 ItemKind CRC32 DAE27694（反编译有符号常量 -0x251D896C）。本轮实际计算 CRC32("CanSetChest u8")=DAE27694，且 ItemKind.json 显示 offset 45、宽1。与 [0277E9E0](../derived/3.0.3/ghidra12.2/c/e9/0277e9e0.c) 结合，非空正常路径是 CanSetItem 后再检查 CanSetChest；空 0xFFFE 可直接返回1。此为独立能力消费者，不得当成所有访客拾取或最终入仓的充分条件。
- [027FE840](../derived/3.0.3/ghidra12.2/c/e8/027fe840.c) 仅作容量返回，不在函数内写入钱包或背包记录；默认可用量99999，满足钱包字段校验时改用解码表达式计算的量。与 [01AED730](../derived/3.0.3/ghidra12.2/c/d7/01aed730.c) 的价值比较，若可用量足够则 true，否则扫描两组各至多20槽寻找 0xFFFE，返回有效槽位判据。由 [0267BA70](../derived/3.0.3/ghidra12.2/c/ba/0267ba70.c) 在角色资源门控后调用。钱包不够与背包无空位须分开；此处尚未证余额写入、找零、面额重新分配或拆分。
- [01AED730](../derived/3.0.3/ghidra12.2/c/d7/01aed730.c) 读取 Price CRC32 718B024D，普通堆叠路径使用01AF02D0的计数，否则乘1；另有类别0x57的特殊价值调整，不能将整个函数命名为仅铃钱金额 getter。
- [01AEDD20](../derived/3.0.3/ghidra12.2/c/dd/01aedd20.c) 与 [01AF0964](../derived/3.0.3/ghidra12.2/c/09/01af0964.c) 均限制原版行索引0x59并读取 Price，后一函数在有效路径返回 Price×param_2。未确定调用者的数量参数语义、面额ID选取及真正写入事务。ADB-073仍为部分静态。
- [027FC440](../derived/3.0.3/ghidra12.2/c/c4/027fc440.c) 先扫描两组空槽；满包时检查普通堆叠资格，依模式选择20/30/40槽扫描上限，依 [01AF28AC](../derived/3.0.3/ghidra12.2/c/28/01af28ac.c) 判定实例兼容，使用 [01AF2610](../derived/3.0.3/ghidra12.2/c/26/01af2610.c) 读取的 signed MultiHoldMaxNum 和01AF02D0 数量更新剩余需求。反编译累计式需原始指令再核对，不将其直接移植为生产堆叠算法。
- [01AF28AC](../derived/3.0.3/ghidra12.2/c/28/01af28ac.c) 两个记录都须满足普通堆叠资格；存在01B032D0与记录 byte3低2位门控、0277D7B4比较及类别0x78的附加参数比较，因此相同ID不充分。byte3和类别特殊位的完整语义仍待恢复。
- [02806344](../derived/3.0.3/ghidra12.2/c/63/02806344.c) 首先调用02805B60，之后扫描0x100字节共32条8字节记录进行0277D7B4匹配，进一步按01AF2E60、02806010及01AF02D0做容量比较。01AF2E60读取另一个 u16 字段0CE69142（offset30），不同于 MultiHoldMaxNum；不把这条32记录路径与普通40槽背包混为一谈。

本节是实际重新阅读仓库已有 Ghidra C 后的静态复核，不是新实机验证，也未独立对每条函数做本轮 ELF 字节级核验。未改变运行时行为字段或生产策略。

### 9.2 状态与下一轮验收

|任务|状态|剩余验收|
|---|---|---|
|ADB-068～071|原始 BCSV CI 验收通过|动态索引初始化另行研究|
|ADB-072|部分静态|真实铃钱拆分、合并、溢出与记录提交|
|ADB-073|部分静态|面额转换、调用参数、拆分合并和实际记录写入|
|ADB-074|部分静态|548 ID 按角色、场景、背包、实例状态验证|
|ADB-075|部分静态|角色字段来源、访客与好友权限完整分支|
|ADB-076|待研究|地图移除及事务回滚|
|ADB-077|待深入|正常离岛、存档及重新加载|
|ADB-078|CI通过|可选独立解包复核 SHA 与 SQLite 查询|
|ADB-079|待实施|版本锁定、只读预览接入、正式上架保持关闭|

下一轮优先从 XREF 产物中定位唯一 hash 物化候选及间接写入者，再完成容量/拆分的写入消费者和地图移除提交链。不要把候选扫描计数当作闭合调用证据。本轮仅更新研究文档，不修改原版资源、生产商城、机器人或数据库生成器。


## 10. 第五轮：ItemCapabilityCore V1.2 与运行时类别索引原版指令（2026-11-29）

### 10.1 原版指令专项实际验收

[46213595877](https://github.com/969981/ACNH_Resources/actions/runs/46213595877)（4830f11）success，实际 artifact [15290104154](https://github.com/969981/ACNH_Resources/actions/runs/46213595877/artifacts/15290104154)，3017142 bytes，SHA256 deb4afcc6640b970f2ff3d5adef62096b78249a2f56ddf10f8c6fe3d360a7c66。新增 adb_native_focus.json；以下来自实际 CI job log 的 matched NSO/ELF 指令，不是新实机记录。

- 01A74014 MOV W24,#0xEB75 / 01A74018 MOVK W24,#0x5270,LSL#16；01A740B4 CMP W10,W24，前一条 LDUR W10,[X9,#-4]，构成字段哈希查找循环，01A740D0读取字段偏移候选、01A740E4缓存偏移、01A740FC读取实际字段值W25。已经定位 5270EB75 字段消费者，尚未闭合 W25 到最终分类索引写入的跨块数据流。
- 01A73FF4 STRH W8,[X10,W9,SXTW#1] 属于相邻 GOT 04BC00C0 路径，不能直接当作 04BC00C8 主表写入。
- 6条 bounded_indirect_store_candidates：01A684C8/01A684CC 对 04BC00C8 GOT 解引用后 +8/+0 写零候选，01A68510/01A68514 对相邻 04BC00D0 路径清零候选；01A74618 对 04BC00C8 路径的 indexed STRH 候选，01A74804 对 04BC00D0 路径的 indexed STRH 候选。保留原始指令与地址，不能将所有相邻表当作同一表。
- ADB-082 下一步：追 01A74618 的 W8、W9、X10  reaching definition、前置分配/计数与循环边界；追01A740FC的W25值来源及消费者；检查01A684C8清零是否在释放之后。新增固定 writer 窗口的提交 c470634，后续 CI [46213711173](https://github.com/969981/ACNH_Resources/actions/runs/46213711173) 已创建，本节写入时尚未确认通过。
- 扩展目标中 01AF0964 有2条直接B/BL候选，01AEDD20有12条、01AF28AC有22条、01AF2E60有4条、027FE840有1条、027FC440有1条。均为静态直接分支计数，不等于独立调用者数量或完整间接调用图。

### 10.2 普通堆叠与玩家资源静态增量

复读 01AF0020、01AF02D0、01B032D0、0277D7B4、02582D8C、02583354、02806010。
- 01B032D0 最终读取 CRC32 06012035；独立复算 CRC32("CanGift u8")=06012035。还包含 01AFCFA0/01AFD600 的 0x18 mask、另一索引表类别0x49及01AEB510门控，不能直接等同 CanGift 原始字段。
- 01AF0020 先判 MultiHoldMaxNum s16>=2，再结合01B032D0和 context+0xB 低两位；01AF02D0 在普通资格不成立时返回1，否则读取 context+0xC 的 u16 加1后取低8位并检查类别上限。0计数边界、实际记录写入、包装语义仍需验证。
- 02582D8C 在 session+0x476<2 与 >=2 有不同玩家索引解析；后一分支涉及 +0x473、+0x48+0x80 stride、+0x7C位图及索引缓存。02583354 根据映射结果、资源状态和玩家记录+0x13D0模式0/1/2返回不同资源路径，不能未经证据把三个模式硬命名为岛主/访客/好友。
- 02806010 与02806344使用32条8字节记录。01AF2E60 的原始0CE69142字段在当前3.0.3的189个ItemKind行全部为0，由下述V1.2 CI逐行原始字节核验。不得据此推断所有背包容量为0，也不得将该字段作为普通堆叠上限；需要确认32记录路径的适用上下文与其他版本。

### 10.3 ItemCapabilityCore V1.2 实际构建

生成器提交 [5324bff](https://github.com/969981/ACNH_Resources/commit/5324bff186acee35dbb88dba2647a7feed4a4f02)，CI [46213658138](https://github.com/969981/ACNH_Resources/actions/runs/46213658138) success。实际 [artifact 15290636917](https://github.com/969981/ACNH_Resources/actions/runs/46213658138/artifacts/15290636917)，2126571 bytes，ZIP SHA256 d251f60b1dcc7e32eb1f1f81739e04c3c90fe6b604f4531c27418cfd13b923bc，SQLite SHA256 2cde13a3909d794287d0f25bec19f38b1110b3659b66551e800f11dde547a0a2（CI manifest 日志）。原始 BCSV 校验、自测、SQLite完整性与外键断言、上传均通过；本轮未独立解包重查数据库。

新增表 item_static_behavior_profile（11178行）和 native_static_evidence（10行）；新增 item_static_behavior_profiles_v1.json、item_special_drop_candidates_v1.json（548条完整记录）、native_static_evidence_v1.json。原有表及JSON保持兼容，旧 item_capabilities_v1.json SHA256不变。实际 manifest：static_can_set_chest=1:10483/0:695，static_can_gift=1:10059/0:1119，secondary_capacity_kind_raw_counts={0:189}；candidate=10486、review=692、enabled=0。所有运行时字段仍NULL，runtime_verified=false。

### 10.4 下一阶段

ADB-078及ADB-083静态构建CI已验收，ADB-080/081/082为部分原版静态；ADB-072/073仍未闭合写入、拆分合并；ADB-074/075仅静态候选及资源分支；ADB-076/077未完成地图移除、离岛保存及实机验证；ADB-079仍待只读接入。新增重点：ADB-084 类别数组分配与填充完整数据流、ADB-085 原版面额写入事务、ADB-086 拾取与地图移除联合事务、ADB-087 离岛重载验证。生产网站与机器人不改，正式启用仍为0。


## 11. 第六轮：原版 CRC32 → 类别索引写入、普通堆叠写入（2026-11-29）

实际 CI [46213711173](https://github.com/969981/ACNH_Resources/actions/runs/46213711173) success，artifact [15291240823](https://github.com/969981/ACNH_Resources/actions/runs/46213711173/artifacts/15291240823) SHA256 c3306264f88c854cf0c291b4efc5a255bc7cfd51003afba05837e6af378477d0；追加完整区间的 CI [46213951560](https://github.com/969981/ACNH_Resources/actions/runs/46213951560) success，artifact [15290622403](https://github.com/969981/ACNH_Resources/actions/runs/46213951560/artifacts/15290622403) SHA256 5167a962a27e06d2c8042a361480a98c19b6477f4964b95bf34c27381b6217ca。以下指令实际来自已匹配原版 NSO/ELF 的 CI 日志；指令地址是 Ghidra VA，Capstone branch operand 是 NSO RVA，需加0x100000再比较。

### 11.1 ADB-082/084 类别表主路径闭合

- 01A74014/18 构造 5270EB75，01A740B4 比较列哈希，01A740FC 加行指针与缓存偏移读取 W25。
- 01A74120/28：另一表头状态分支将 W25 传入 01A88150（NSO RVA 01988150），返回索引须<189，否则归零。该分支函数内部仍待闭合。
- 常规路径 01A74160/64 检查单条哈希缓存；冷路径 01A741E8 将 X25置0，01A74224 比较189，01A74238 从 NSO RVA 0491CB20+1260+8*index 取字符串指针。01A742C0 初始化CRC=-1，01A742C4 CRC32B，01A742C8 逐字节，01A742D0 取反，01A742E8 STP W9,W25 保存 hash/原始序号。01A74300 追加指针列表，01A7430C 增加计数。
- 01A743B0起排序指针（比较 hash），01A74374～01A743A8 二分搜索，01A74524/34 最终匹配 W25，01A7454C 读取匹配记录+4原始序号，01A74554 检查<=188；01A74580～90 缓存 hash/索引。01A74594保存W8至栈；01A74610恢复后 01A74618 STRH W8,[X10,W9,SXTW#1]，目标来自 GOT 04BC00C8 → 05326EC0 的+8数据指针，W9为经过 BCSV 行号、元素数双重边界检查的索引。普通哈希分支已经静态连通。
- 01A68488～01A684CC 从同一 GOT 取对象、非空数据指针经不同资源处理路径，随后 STR XZR,[X21,#8] 和 STR WZR,[X21] 清零。相邻 04BC00D0 是独立表。仍未闭合分配调用及所有初始化入口。
- 提交25e2b2d与e3d09d3扩展专项 CI：读取原版189个字符串指针和RELR/RELA相对重定位、恢复原版字符串CRC，逐项比较ItemKind CSV行序与集合。此结果必须以实际后续 CI 为准，不能先声明189条完全一致。

### 11.2 ADB-080/081 普通堆叠写入和背包记录提交

重新读取01AF4104、01AF2BC0、027FAA50、027FA2DC、0277B494、02673A50。
- 01AF2BC0 根据原版 signed MultiHoldMaxNum 校验 1<=输入数量<=上限，并再次调用01AF0020；成功直接写 context+0xC 的单字节为 quantity-1。结合01AF02D0的读取路径和该上下文构造中的8字节记录复制位置，普通计数编码有读写双向静态证据；不能推广到面额、所有FreeParam或包装。
- 01AF4104 先校验两个非空实例、普通堆叠资格及兼容性，再读两数量和上限，计算合计。超过上限时分别调用01AF2BC0设置上限和剩余，返回两条8字节输出记录；否则设置合计，第二输出保持默认空记录。输入不满足时第一输出亦可为默认记录。该函数只计算输出，不等于已落盘。
- 027FAA50 可调用01AF4104和027FA2DC更新已有槽，并经0277B494处理空槽；027FA2DC按分区容量和槽位检查，0277B494对目标槽索引做界限检查，通过资源对象虚函数取槽地址，实际写u16/u8/u8/u32共8字节，并可复制最终记录至输出参数。
- 02673A50 在成功后调用02649BF0、按mode调用02674040/02673DE0、最后02674420刷新。02674420根据背包选中索引读取实际槽位并调用02816C30更新另一对象。该证据仅背包记录路径，不等于地图移除或联机持久化原子性。

### 11.3 ADB-072/073/085/086 特殊面额与地图对象待闭合

- 01AF0964仅2个直接分支调用点 00C1AF5C / 00C1C980，均前置类别0x59、W1从同一资源对象+0xDF58读取，返回后进入各自后续路径。还未证明该参数是拆分数量或价格倍数；不能当作面额写入。
- 01AEDD20的12个直接调用点中 027FF05C / 027FFFB8 位于背包相关地址区间，附近还有027FAA50的调用点027FFB54 / 027FFBA0 / 02800130 / 028001A4。下一轮按函数边界确认真实写入，而不是按地址相邻推断调用链。
- 0242E2CC调用026738B0后未直接消费返回值，随后调用022BBC50。后者在param1+0x54==1时调用022CA650并清理自身多个记录/字段（+0x14/+0x1C设0xFFFE等）；仅确认局部状态更新，未证明它就是地面格子移除，更不能宣称拾取成功和地图移除已经原子提交。继续追022CA650及其下游、失败/回滚和同步保存。
- 0232697C 的直接调用点024287B4 / 0242A344 / 02557A68，为场景权限与输入路径的具体下一批追踪点。

当前V1.2数据库不变，未改变任何运行时能力NULL或正式上架政策；本轮没有运行游戏或直接修改原版资源。ADB-082普通CRC到u16写入链静态闭合，ADB-084分配及替代路径仍未闭合；ADB-080普通堆叠合并及写入静态证据增强，ADB-085/086仍部分静态。

### 11.4 原版标签提取验收边界

CI 46214046378 虽然 success，但实际日志 resolved=0、189条均报 unterminated string，原因是提取器将 NUL 写成字面反斜杠+0。不是原版标签缺失，不能算验收。已提交 bc584e1 修复为 bytes(1)，88b81b1 增加 resolved==189 与 CSV count==189 的硬断言；对应 CI [46214135823](https://github.com/969981/ACNH_Resources/actions/runs/46214135823)、[46214152001](https://github.com/969981/ACNH_Resources/actions/runs/46214152001) 尚未取得新结果。下轮优先读取实际标签及匹配数，若行序不同则单独保存原版枚举索引映射，不改写既有静态数据库。


## 12. 第七轮：双字符串域完全恢复与 ItemCapabilityCore V1.3（2026-11-29）

### 12.1 ADB-088 实际验收与上一轮解释修正

[46214152001](https://github.com/969981/ACNH_Resources/actions/runs/46214152001) success，artifact 15290248824，SHA256 efa9ead295512f81bd9894fe06ea083e9bd2cc14cf662e2820f85f8da04c9ba9。189条均解析成功；旧报告与英文列匹配为0，是比较域不一致，并非类别缺失。独立将实际CI日志与ItemKind CSV逐行比较，日文列hash_036E8EBE为189/189。

提交 [c1f7137](https://github.com/969981/ACNH_Resources/commit/c1f7137aff5bcb0f45d58c96cb2f21c4d8a68d0b) 修正域比较，并沿01A88150的GOT 04BB8F90相对重定位+0x830提取第二套字符串表。实际 [46216741112](https://github.com/969981/ACNH_Resources/actions/runs/46216741112) success；artifact [15291759430](https://github.com/969981/ACNH_Resources/actions/runs/46216741112/artifacts/15291759430)，3052915 bytes，SHA256 0497288bb45a75e2bd5a307c0871e8e31d717679b94fafaaea71ebf6803acdd6。两套指针表均由原版NSO重定位恢复，CI硬断言189条、正确域逐行一致、189个不同CRC32。

| 域 | 原版指针表VA | BCSV列 | 逐行 | CRC32唯一 |
|---|---|---|---:|---:|
| 日文 | 04A1DD80 | 036E8EBE | 189/189 | 189 |
| 英文 | 0495C4B0 | 87BF00E8 | 189/189 | 189 |

01A74118检查BCSV头+0xB；非零路径01A74120→01A88150，传入字段hash及NULL字符串，按英文表查找；另一条内联路径计算日文表CRC32。这是两种字符串域，不应将上一节内联日文CRC分支直接等同于英文静态join。11,178条ItemParam的5270EB75字段均按英文域与原版BCSV验证关联（V1.1～V1.3）。本轮确认两套域的枚举行序一致，未读取运行时数组内容、未恢复全部分配入口。0x59=89=Turnip，0x5A=90=TurnipExpired，0x86=134=Money，已由双原版表及BCSV证实，不要与ItemKind hash_54706054字段中的kind_id混淆。

### 12.2 ADB-089/090 实际构建

提交 [be2a284](https://github.com/969981/ACNH_Resources/commit/be2a2844b2906cc6e51bf01a32af1563eafe1780)，[46216805879](https://github.com/969981/ACNH_Resources/actions/runs/46216805879) success。实际 artifact [15292750092](https://github.com/969981/ACNH_Resources/actions/runs/46216805879/artifacts/15292750092)，2149695 bytes，SHA256 afd7c6f0f98fdb5eaf38ab92023d3de277043724f953372d5daa6de602e860c7；SQLite SHA256 c44fefc1acdc4d3d3da3225cb4279e3c648a2876d6c6b67de2e4dfb7a6994097。新增 item_kind_label_domain 表（189行）及 item_kind_label_domains_v1.json，包含BCSV行号、英文/日文标签和各自CRC32、原始kind_id。BCSV日文标签同时逐行回读原始二进制字段，避免只依赖CSV。生成器基于原始BCSV独立构建，原版ELF域表由另一专项CI交叉验收。

普通堆叠数量模型穷举3/5/10/30/50/99六类上限的13335种正数有序组合，并覆盖不兼容、0数量、超上限、特殊-1、低字节溢出拒绝。模型是静态算术参考，不调用游戏原生代码，不代表实际实例兼容或实机堆叠通过。所有11,178运行时能力字段仍NULL，正式enabled仍0。保留旧表与字段。CI日志验收成功，未独立解包SQLite。

### 12.3 普通记录布局与地图动作新证据

01AD5D04 明确将8字节输入复制进上下文+8（u16）、+0xA/+0xB（u8）、+0xC（u32）；与01AF2BC0成功时写context+0xC单字节的路径结合，普通堆叠数量编码对应实际8字节记录+4的低字节（quantity-1），而非将整个u32 FreeParam覆盖。仍须01AF0020、兼容性与类别上限验证。

022CA650（被022BBC50调用）搜索由PTR_DAT_04BBC218管理的资源槽（0x518步长，候选+0x2C状态=0），构造携带8字节道具、玩家索引、两个坐标候选和模式3的描述对象，调用022B1CB0。022B1CB0在入口+0x11为非零时检查索引、资源对象和虚函数类型谓词，并复制描述字段至目标对象+0xC..+0x2F；随后调用013930E4并返回低位结果。上述属于动作资源填充及后续分派证据；目前没有证据可将其命名为地图格子删除，022CA650返回void，亦不证明拾取/地图移除原子事务。下一步追013930E4、02649BF0后续调用及专用地图对象写入者。

ADB-088 双原版字符串域已验收；ADB-089 静态数量模型通过；ADB-090 V1.3 CI通过；ADB-084分配、ADB-085特殊面额写入、ADB-086地图移除、ADB-087实机离岛重载仍未完成。原版资源及商城/机器人不改。


## 13. 第八轮：特殊面额写入、FreeParam/实例标志及离线编解码 V1.4（2026-11-29）

### 13.1 ADB-085 大头菜原版面额构造与背包写入

- 01AEDF10 按请求面额遍历 DAT_0532A840+0xB20/+0xB28 管理的道具索引，要求类别索引0x59，读取 Price CRC32 718B024D（构造路径读取u16），匹配后输出u16 ID、清零后续u16/u32，并调用0277D4AC规范化。找不到值或超65535时原版存在0x0A48回退；离线SDK不复制这个回退，未知面额明确拒绝。0x0A48=2632是已核验的10大头菜ID。
- 027FF9E0（覆盖027FFFB8等调用点）先扫描两组空槽，按param_3/10计算100面额记录数量，经01AEDF10和027FAA50插入；再处理剩余十单位数。已有槽为Turnip且面额满足条件时，使用01AEDD20读取旧面额，按10-旧面额/10计算剩余空间，再构造新面额ID，调用027FA2DC更新旧记录。其余路径调用027FB5C0、027FAA50等；02648C90为关联消费者。证明存在真实记录写入链，但未证明所有中间失败有事务回滚；初始循环未直接消费每次027FAA50返回值，不能声明原子操作。
- 027FEEE0（覆盖027FF05C）是混合容量计算，考虑空槽、大头菜面额余量、钱袋及钱包条件，不是大头菜写入函数。02800290调用此函数递减寻找可满足数量；02800480含Money类别、钱包及普通数量检查，暂保留计算消费者定位，未判定为钱包写入。
- 01AED584 对Money类别0x86要求01AED730返回值>999；这不是Money的全部有效面额规则。108个钱袋面额的ID关联已由原始BCSV确认；实际钱包修改、钱袋拆分及合并仍待研究。

### 13.2 ADB-091/092 原版位域静态证据

01AFC110 在类别字段CRC32 90BC0855（CanFtr u8，ItemKind offset36）非零时，根据输入低位设置context+0xA（record+2）mask 0x20；01AE59B0亦消费此位。01AFA2DC 在道具目录、01AF93E8、01AE59B0及bit2条件后写record+2 mask 0x03；bit2 mask 0x04为读取门控。01B09F44在特定分支清除context+0xC / record+4的u32 bit16。由于尚未确认业务语义，分别登记raw mask，不命名为包装、颜色或已放置状态。01AFD600根据分支返回context+0xC或+0xE，证明不同实例的参数区域可能不同，不能统一解释FreeParam。01ADAB50沿04BC0148的另一162类别表读取CRC32 C89FB7AF的u16位集合并清除bit0，相关源表身份尚未闭合。进一步对照元数据：ItemRemake(1306行)包含0CB402A3 offset118/u16，ItemParam包含CB5EB33F offset276/u16，ItemOutfitCategory(117行)包含42AD246A offset74/u16。上述字段语义尚未完全解析，后续需逐行原始字节验证及消费者关联。

### 13.3 ADB-086 地图对象路径

013930E4组装描述数据后调用01395654；后者含session与资源对象检查，调用01395DD4、013961B0、01396358、01396898等。01395DD4经0138F8C0进入空间范围/坐标、场景一致性及资源检查；01396358调用资源对象+0x58虚函数，01396898根据状态选择回调。尚未证明这一路径写入地图8字节格子，不能将空间检查或动作资源提交误报为地图道具删除。下一步按目标VTable及地图数据对象追实际写入与拾取失败补偿，再做离岛重载验证。

### 13.4 ADB-093/094 离线参考SDK与V1.4实际验收

提交11f79ea新增Scripts/acnh303_item_record_codec.py，仅离线8字节结构、原始字段读取、普通数量低字节修改（要求调用者显式提供实例资格且校验现有数量/最大堆叠）、精确面额ID查询。无实时内存/地图/存档写入接口。提交b54d49b新增item_record_codec_profile、item_record_field_evidence及对应JSON，保留旧版能力字段、原始规则和正式启用政策；未确认位域不提供具名写入。初次CI [46220896430](https://github.com/969981/ACNH_Resources/actions/runs/46220896430) failure，ModuleNotFoundError由sparse-checkout未包含新模块导致；提交b76bfdd修复checkout和push触发路径。

实际 [46220962545](https://github.com/969981/ACNH_Resources/actions/runs/46220962545) success，artifact [15293712584](https://github.com/969981/ACNH_Resources/actions/runs/46220962545/artifacts/15293712584)，2280720 bytes，SHA256 f6b6638d7bb2a667c588539b2a91c0eb881972845b341dce3bb5ada63bdcd05c；SQLite SHA256 2cbb4362d5f66801e419e4cf86e99f519c88faffccecf47b965c8d6b80c27cf4。实际manifest：opaque 10808、ordinary_count_low_byte_conditional 252、denomination_id_lookup_only 118；8条字段证据；118个面额索引全量核验；13335个普通堆叠算术组合保持通过；runtime字段仍全部NULL、enabled=0。此次未独立解包SQLite，仅验收CI实际日志/产物元数据。

ADB-085大头菜静态写入链增强、Money待闭合；ADB-086动作资源/空间检查已追至下层，地图实际移除待确认；ADB-091/092部分位域确定，业务命名未知；ADB-093 Python离线参考模块已通过CI，C#/TypeScript SDK及商城/编辑器/机器人接入未实施；ADB-094 V1.4 CI通过。下一阶段优先核对01ADAB50的源表与C89FB7AF、01AFD600指针分支、ItemRemake参数与包装/变种语义；确认钱袋实际写入和地图事务；以同一JSON规则及测试向量生成跨语言SDK。原版资源、生产网站和机器人保持不变。


## 14. 第九轮：ItemRemake 引用闭合、ItemOutfitInfo 候选源及跨语言编解码（2026-11-29）

### 14.1 ADB-096 全量原始改造记录关联

实际 CI [46221510732](https://github.com/969981/ACNH_Resources/actions/runs/46221510732) success；产物 [15293913376](https://github.com/969981/ACNH_Resources/actions/runs/46221510732/artifacts/15293913376)，151466 bytes，SHA256 51c3176a49a9e0ba30abd7cd73e62e1c0f6673212a3d9a63e139843e5c2b3c1c。新增Scripts/acnh303_remake_audit.py，以原始BCSV字节验证ItemParam CB5EB33F（offset276/u16）与ItemRemake 54706054（offset80/u16）之间引用。11178条道具中9393条为65535哨兵，1785条有引用，覆盖全部1306条ItemRemake，缺失0。原始ItemRemake BCSV SHA256 2de2e462e8d62ff630d8b242b7d96ebb2e1b3451c1e9add813e4bd23ae528697。输出remake_reference_audit.json及remake_reference_rows.json，包含双方行SHA256与选择器原始值。引用存在不等价于实机可改造。

01AFCFA0 从ItemParam读取CB5EB33F、排除-1、在DAT_0532A7C8对象按ID查记录，再读取0CB402A3低字节（signed char）；值<8则返回值+1，否则返回0。1306行原始u16分布：255=1046，1=6，2=19，3=38，4=47，5=23，6=32，7=95。255的低字节为-1，候选返回0；其余选择器仅保存原始值和条件算术结果，不能认定是颜色数量或家具改造类型。未复核所有运行时回退分支。

### 14.2 ADB-095 162行来源候选、另一个六项参数分派

全量扫描BCSV元数据，ItemOutfitInfo同时满足162行与C89FB7AF字段（offset143）。CSV width_hint=5是推断宽度，01ADAB50实际读取u16再清除bit0；因此下一版从原始BCSV读取前2字节而不是按5字节整数解释。01ADAB50消费04BC0148→DAT_05326AF0的162类映射，并从DAT_0532A7A0取参数记录。01AFD600则使用另一个04BC0288→DAT_05327160映射，检查枚举<6，case1受类别CanFtr门控，case2调用01AE4D10，case3受类别0xA8或0x61门控，case4类别0x78返回record+6，case5类别0x9D返回record+4；其他分支返回NULL。两种枚举域不可混淆。尚未完整恢复6项枚举的名称和原版初始化写入者。

原版专项 [46221550290](https://github.com/969981/ACNH_Resources/actions/runs/46221550290) success。实际日志中的有界地址形成引用候选：04BC0148及其数据别名90，04BC0288及其数据别名11，DAT_0532A7A0及+8为36，DAT_0532A7C8及+8为21。候选包括01A7B568/01A7BB88（162类）、01A92C60/01A92D60/01A966E8/01A96704/01A970E8/01A97104（六项类别），不能直接将引用计数当成写入者数量。后续按原始指令窗口验证hash域、数组填充及类型字符串。

### 14.3 ADB-098～100 跨语言离线SDK已实际验收

新增sdk/item-codec/csharp/ItemRecord.cs、ItemCodec.csproj及Program.cs；sdk/item-codec/typescript/item-record.ts及test.ts。Python生成统一测试向量Scripts/acnh303_codec_vectors.py，真实V1.4数据库作为118面额的来源。CI46221510732实际输出vectors 4 203 121；C# vectors passed: 328，TypeScript vectors passed: 328。四组原始记录往返、197个有效普通数量、6个拒绝场景、118种面额及3种无效查询；Python生成向量和自测通过。数量接口要求显式instanceEligible参数，保留其余字节，无实时内存/地图/存档写入。当前为参考实现，C#以net8.0测试工程验收，TypeScript以Node24执行类型剥离模式测试，未独立进行tsc类型检查或发布NuGet/npm包，生产接入未实施。V1.4仍为当前主数据库，未发布V1.5。

扩展ItemOutfitInfo原始BCSV审计提交8b92ab0，首次工作流46221613069失败，之后778dd66补充稀疏检出ItemOutfitInfo.csv及原版bcsv；[46221625710](https://github.com/969981/ACNH_Resources/actions/runs/46221625710) 当前待验收。追加审计会读取143起5字节、验证CSV hex表示、以实际u16记录native_mask，并对ItemParam各4字节列统计英/日标签CRC匹配数。只将CRC覆盖作为候选证据，不自动认定运行时关联。仍未独立解压产物或进行实机验证，地图移除、铃钱原生写入与包装业务语义尚未闭合。


### 14.4 补充：参数分支具体类别及审计错误修正

结合已验收189类原版行序，01AFD600的case3对应0xA8 SmartPhone（168）或0x61 CraftPhoneCase（97），case4对应0x78 Fence（120，返回record+6），case5对应0x9D SettingLadder（157，返回record+4）。仅确认条件与指针，不据此推导颜色数量或位宽。46221625710实际失败于CSV末列格式断言：部分5字节原始值在CSV被解码为可打印短字符串（空格、p、反引号、@），而非hex。a082327修正为hex直接解码、其他文本按UTF-8补零至5字节后与原始行比较；ItemParam候选CRC扫描直接读取原始4字节，不假设CSV全部为十进制。修复CI [46221713278](https://github.com/969981/ACNH_Resources/actions/runs/46221713278) 待实际验收。原版引用审计、328个跨语言向量的既有通过结果仍有效。


## 15. 第十轮：原始服装位域恢复、V1.5及参数表生命周期（2026-11-29）

### 15.1 ADB-095 原始位域审计实际通过

46221713278失败于首行断言：CSV空字符串对应原始5字节0002000000，证明通用转换器NUL截断导致实际数据缺失。6654a97修改审计器：hex表示必须全字节一致，文本表示校验NUL前UTF-8前缀，记录尾部信息是否丢失，始终以原始BCSV前2字节计算u16并清除bit0，保留全5字节及行SHA。实际 [46221926304](https://github.com/969981/ACNH_Resources/actions/runs/46221926304) success，162行完整，136行CSV有损。原版ItemOutfitInfo SHA256 3b54df231cbb5d5fbee880e5d5eb372c5ddec112ae70af77c42bde710d461d33。

原版mask分布：512=128，2=8，256=5，4/8/14/8204/1024各2，其余4104/12290/4098/4106/128/32/112/96/0/64/2048各1。Bit9有128行，Bit1有13行，Bit3有8行，Bit2有6行，Bit8有5行，其余bit4/5/6/7/10/11/12/13部分出现。具体服装槽位语义未确认。

ItemParam raw 4字节CRC候选扫描：7724BF93匹配11178/11178英文标签，9A3FB47C为11171，094E5AF8为11165等；高覆盖可能来自共同默认值，尚未证明真实关联。后续必须排除默认值并核对原版字段hash→字符串解析→数组写入，禁止将该候选直接写为正式道具关联。

### 15.2 ADB-102 原版参数数组实际写入与分配

提交0637fc0的[46221936927](https://github.com/969981/ACNH_Resources/actions/runs/46221936927) success。实际原始指令：
- 01A7B568从GOT04BC0148取得对象，01A7B574读取count，01A7B578/7C边界判断，01A7B584读取+8数据指针，01A7B588 STRH W8,[X10,W9,SXTW#1] 写入。W9来自BCSV行号计算，W8从栈恢复，完整上游字段仍待闭合。
- 01A7BB88/01A7BBA8使用相邻独立GOT04BC0150，不是04BC0148写入。紧随01A7B5A8/AC出现9FEB9DA6是下一字段处理，不能误认成前一写入字段。
- 01A92C60读取04BC0288，01A92C6C计算W20×2字节，01A92CB0调用资源分配虚函数+30，01A92CB8/CC0保存count/data；01A92D10/1C/28/34/4C按u16清零。
- 01A966E8/01A96704读取04BC0288，01A966F0/F4/F8检查范围，01A96708读取+8，01A9670C STRH W9,[X10,W8,SXTW#1]写入行序对应的枚举。01A92D60及01A970E8/01A9710C属于相邻独立04BC0290对象。
- 新增656347b，上游完整区间采集01A7AF00..01A7B590、01A95D00..01A96710，[46222014187](https://github.com/969981/ACNH_Resources/actions/runs/46222014187)尚未验收。六项枚举名称、原版字段hash及每类关联仍未知。

### 15.3 ADB-101 V1.5 实际构建

c65fb09新增独立V1.5增量构建，d58d874接入跨语言工作流。[46221980560](https://github.com/969981/ACNH_Resources/actions/runs/46221980560) success，实际artifact [15294555596](https://github.com/969981/ACNH_Resources/actions/runs/46221980560/artifacts/15294555596)，2596683 bytes，SHA256 88acb818072e1094fad13093ffda30ca9b7bd9e091530d444d5c4b4bd84b9c48，SQLite SHA256 99ca3069357316d0640542afc310d831c454d1ad611e71f8db9fc7f621d20606。保留V1.4全部已有内容，验证输入manifest文件SHA，新增item_remake_reference 1785行（覆盖1306不同remake_id）及outfit_parameter_mask 162行，含raw_u16、native_mask、raw_5_bytes、csv_lossy、来源行SHA；独立保存4份审计JSON。SQLite完整性及外键检查通过，原有11,178道具、candidate10486/review692、enabled0及runtime_verified=false保持。outfit_item_join_verified=false，未将候选CRC关联落入道具级正式表。未独立解压复核产物，未正式Release，未接入生产商城/机器人。


## 16. 第十一轮：两套参数映射的原版字段、双语枚举与V1.6（2026-11-29）

[46222014187](https://github.com/969981/ACNH_Resources/actions/runs/46222014187) success。01A7AF84/88 materialize 7724BF93，原版ItemParam读取该字段，01A7B098调用01A8CDD0（另一分支内联162项CRC32），01A7B09C比较0xA2，最终01A7B588按行写u16至04BC0148映射数组。01A95DB0/B4 materialize 6B749E8A，属于ItemKind；01A95E04读取字段，随后两条六项字符串CRC路径，01A9661C读取匹配枚举序号，01A9670C写入04BC0288数组。两套字段和消费者的静态证据成立。

63ac3e1的[46223009595](https://github.com/969981/ACNH_Resources/actions/runs/46223009595) success，从原版重定位恢复服装日文表VA04A29A60，162/162逐行匹配BCSV日文列、CRC32唯一162；六项类型日文VA04A32AC8、英文VA04A32A60各6条。英文服装表第一次e581b89直接把GOT地址当表基址，46223032693 failure；2de759f改为先解析04BBE238相对重定位再加760，[46223102900](https://github.com/969981/ACNH_Resources/actions/runs/46223102900) success，英文表VA049C0770、162/162逐行匹配、CRC32唯一162。两域均已独立从CI日志与原版CSV逐行比较，未读取实机数组。

| Native index | English | Japanese | ItemKind count |
|---:|---|---|---:|
|0|None|なし|166|
|1|Ftr|家具|8|
|2|Tool|道具|11|
|3|Smartphone|スマホ|2|
|4|Fence|柵|1|
|5|SettingLadder|設置ハシゴ|1|

Ftr包含Ftr/Counter/Pillar/Gyroid/Bromide/Poster/DoorDeco/EventObjFtr；Tool包含FishingRod/Net/Shovel/Axe/Watering/Slingshot/ChangeStick/SubToolEatRemakeable/Basket/Lantern/SubToolRemakeable。Smartphone包含CraftPhoneCase/SmartPhone。原版case4 Fence返回record+6，case3/5分别按手机/手机壳与梯子返回record+4，case2另有工具参数门控；不推导具体颜色或图案bit宽。原版enum标签为参数分派，不是可改造能力保证。

8eedc82的[46223073324](https://github.com/969981/ACNH_Resources/actions/runs/46223073324) success：所有11178条ItemParam的7724BF93原始u32与ItemOutfitInfo英文CRC匹配，无缺失，覆盖157/162类型。None 5189，Tops 1362，Onepiece 1076，Bottoms 776，HeadCap 513，Socks 364；其余含工具、手持物等，不能将5989条非None全认定为服装商品。b87bda8的46223150907 success，验证189条ItemKind原版字段对六项类型的静态join。V1.6候选befd05a/e38e015新增native_parameter_type、kind_parameter_type、item_outfit_reference三表，保留V1.5、原始数据和runtime未知。V1.6数据库自身尚未消费独立ELF产物核验，故native_enum_order_verified字段保守保留false（独立CI已匹配，需后续统一证明输入链），正式业务启用仍不变。构建验收[46223180112](https://github.com/969981/ACNH_Resources/actions/runs/46223180112)。后续优先完成统一原版枚举证据输入、1785条改造颜色/图案选择器细化、原始包装状态消费者；铃钱实际写入和地图移除仍未闭合。

### 16.1 V1.6 实际验收

46223180112已完成success。实际产物 [15294414976](https://github.com/969981/ACNH_Resources/actions/runs/46223180112/artifacts/15294414976)，3622291 bytes，SHA256 17df21fba7c5276eba78c9e864d96aea1c27c489c5cd7db1a29c89accf44b6c3；SQLite SHA256 16cf1b17e41433a4ab5de2c522bd4a68ccdfc67ca7875181c119357d95bb4add。manifest实际确认11178道具、6参数类型、189类别参数映射、11178服装参数静态关联、157不同outfit_id、candidate10486/review692、runtime_verified=false。SQLite integrity/foreign-key断言及前置跨语言CI均通过，未独立解压；V1.5同批仍保留为单独产物。正式Release未发布，生产应用未变更。


## 17. 第十二轮：改造选择器、参数位域及同流水线原版证明 V1.7（2026-11-29）

### 17.1 两套选择器全量原始数据

01AD7260读取ItemParam CB5EB33F后查ItemRemake，读取B0304B0D（offset99/s8），有效正常路径signed<8时返回signed+1，否则0。01AFCFA0同理读取0CB402A3（offset118低字节/s8）。原版两者有独立资源缺失/回退路径，不可把纯表模型当成任意实例的原生返回值。1306条原始BCSV字段全量验证通过，A数量分布0:50,1:3,2:91,3:177,4:231,5:199,6:195,7:106,8:254；B数量分布0:1046,2:6,3:19,4:38,5:47,6:23,7:32,8:95。A非零1256行，B非零260行。未确认所有类别的业务名称、默认值及合法颜色/图案组合。

### 17.2 原版实际半字读写证据

571cfa5的[46223480589](https://github.com/969981/ACNH_Resources/actions/runs/46223480589) success，原版直接B/BL候选数：01AFD600=221，01AD7260=408，01AFCFA0=142，01AF4C7C=2，01ADAB50=126；非独立调用者数量，不覆盖间接调用。
- 01AF28AC的Fence 0x78分支调用01AD7260、01AFD600，读取u16&7，超出选择器A数量或不可用时回退0，再比较双方；Fence参数指针为record+6。实际01AF2B34/6C的指令窗口在专项产物中。
- 00BE2C30调用A数量，00BE2C34/38比较输入，00BE2C40调用参数地址，44检查NULL，48 LDRH，4C UBFX X9,X20,#0x20,#3，50 AND W8,W8,#0xFFF8，54 ORR，58 STRH，证实低3位写入及其他位保留。
- 01AFDD00调用参数地址，01AFDD0C UBFIZ W8,W8,#3,#2，01AFDD14 AND W9,W9,#0xFFFFFFE7，18 ORR，1C STRH，写bit3..4模式0；01AFDDD4..01AFDDF0相同写法模式1；01AFDFB8..01AFDFD4及01AFE02C..01AFE048写模式2。01AF4C7C检查mask0x18==0x10（模式2）。业务名称待证实。
- 01AFDD38调用参数地址，01AFDD40 LDRH，44 UBFIZ W9,W19,#5,#8，48 AND W8,W8,#0xFFFFE01F，4C ORR，50 STRH，确认bit5..12八位值。01AFDFEC..01AFE004存在七位值后加0xC80；01AFE060..01AFE078七位值直接写入。不能把后八位一概命名为普通图案号；需结合模式、原版自定义图案目录及输入范围。上述是已证实的条件式u16局部写入，不是所有FreeParam通用位域。

### 17.3 V1.7 同流水线原版证据集成

0fcf2b0新增Scripts/acnh303_item_capability_v17.py；97cd308接入同一工作流，以实际匹配原版NSO/ELF生成adb_native_focus.json及summary，硬断言Build ID及四域原版标签逐行一致、各域CRC32唯一；校验V1.6输入manifest所有文件SHA。只有通过这些检查才将11178条outfit引用的native_enum_order_verified置1，outfit_item_join_verified=true为静态证据而非实机。新增remake_selector_profile 1306行、remake_selector_profiles.json、native_parameter_domain_proof.json，并验证1785条引用全部可关联选择器、SQLite integrity_check/foreign_key_check、enabled仍0。未写具名颜色/图案接口。

实际[46223530058](https://github.com/969981/ACNH_Resources/actions/runs/46223530058) success；artifact [15294544385](https://github.com/969981/ACNH_Resources/actions/runs/46223530058/artifacts/15294544385)，3739612 bytes，SHA256 603a18465dccb84961c38e3960182cc5044209fde6ec216946279afa54466987；SQLite SHA256 a00e7efdd81b3fe1f87d039a0b31e63c4e5f4fadde947de08c814226d52e9af3；native_focus SHA256 9c3f55a814ff842ad62a38ba64e71a1915bc71dedaa77d0d4cf14a2babe3bcb4。原版四域162+162+6+6已在同流水线验证。V1.5/V1.6同批保留。未独立解压产物、未正式Release、未实机验证或修改商城/机器人。下一阶段追01AFDCCx/01AFDD70/01AFDE50各完整函数起始地址、模式0/1/2的业务输入、自定义图案边界及服装互斥消费者；原版铃钱写入、地图删除和包装仍待闭合。


## 18. 第十三轮：改造模式写入、编号归一化及跨语言参考实现（2026-11-29）

- 01AFDCC4完整函数：B选择器非零，输入为0或signed输入小于B数量；先清模式bits3..4，再要求输入高16位为0、B非零、参数指针非NULL，写bits5..12。原版存在先改模式后失败的路径，不等价于原子操作。
- 01AFDD70：B非零，01B006B0返回2，signed输入<256；写模式1，再检查高16位及B/指针，写低8位到bits5..12。不能仅凭bit模式命名具体图案类别。
- 01AFDE50：排除原版PTR_DAT_04BB3170所指哨兵（实际值尚未提取），B非零且01B006B0为1或2；输入u16，高5位分组、bits7..10子类型、低7位编号。00706E58初始化32项顺序0..31的分组列表；分组26、子类型2、低7位<9的路径模式2且附加值=100+低7位（加0xC80）；其他路径要求(input & 0x7C)<=99，等价低7位0..99，写模式2和低7位。上述只是静态编号转换，不证明图案实际存在/已解锁。原版可能先改模式后返回失败，离线SDK刻意仅建模正常成功路径及拒绝，不复制部分副作用。
- 01B006B0经ItemParam CB5EB33F取得ItemRemake记录，04BC02E0映射表读取u16<3，失败回退0。0253c13的[46224654675](https://github.com/969981/ACNH_Resources/actions/runs/46224654675) success；04BC02E0数据别名05327170/05327178，01AAD384读取count并边界检查、01AAD3A0取对象、01AAD3A4取data、01AAD3A8 STRH W9,[X10,W8,SXTW#1]实际写入；相邻01AAD59C属于04BC02E8，不混用。01AFDCC4直接B/BL=13、01AFDD70=10、01AFDE50=10、01B006B0=12；不等价于唯一调用者数量。6b601dc追加上游01AACF00..01AAD3AC指令，[46224791826](https://github.com/969981/ACNH_Resources/actions/runs/46224791826)待验收。
- eff3263、5c5d012、12568be新增Python/C#/TypeScript离线RemakeCodec，显式instance eligible、B数量1..8、能力0..2由调用者提供，模式0值0..B-1、模式1能力2且0..255、模式2能力1/2且普通0..99或显式special 0..8归一化到100..108。只修改word mask0x1FF8，保留0xE007；不接受mode3，不构造原生图案ID、不直接修改8字节道具或游戏。d02c57c/813f140增加两端测试，56ce260接入CI。46224760824的Python/C#/TypeScript测试步骤已通过，最终上传及完整工作流当时尚未结束。当前V1.7仍为正式已验收数据库，V1.8暂不构建，待三项能力表字段和原版标签闭合后再纳入逐条改造profile。生产商城/机器人、原版资源未修改，未实机验证。

### 18.1 实际最终验收

[46224760824](https://github.com/969981/ACNH_Resources/actions/runs/46224760824) success；实际Python生成1353个新向量，C#/TypeScript各通过328旧向量及1353新向量。专项artifact [15295646787](https://github.com/969981/ACNH_Resources/actions/runs/46224760824/artifacts/15295646787)，704114 bytes，SHA256 64aa985f70495013ffcdc123f059a2adbc0ef3b6f970c65a94885832501cdc5f。原版联合构建仍为V1.7，artifact 15294894795。46224791826 success，01AAD040/48 CRC32B、01AAD050保存hash/index0、01AAD088/90保存index1，01AAD318读取序号，01AAD31C限制<=2，01AAD3A8写u16；当前窗口尚未包含完整上游字段加载及所有字符串构造，不能宣称三项枚举名称已恢复。下一轮扩展窗口并解码两个域的常量字符串，建立ItemRemake逐行能力映射，再构建V1.8。未独立解压产物，未实机验收。


## 19. 第十四轮：三项改造能力、公共图案与栅栏候选资源 V1.8（2026-11-29）

77d7f3e的[46225343174](https://github.com/969981/ACNH_Resources/actions/runs/46225343174) success。01AAC918/91C构造35917E05，01AACB88比对字段hash，01AACBC4读取原版ItemRemake u32；01AAC850..01AACA80常量CRC32B序列恢复英文None、MyDesign、CommonAndMyDesign（日文なし、マイデザ、汎用&マイデザ）。01AAD050/01AAD090/01AAD0C0记录原版0/1/2序号，01AAD318读取、01AAD31C检查<=2、01AAD3A8写入。三项能力不同于mode字段及六项参数类型。英文CRC分别3751981041/3580584712/1950466997，日文1746233816/1123392290/806671838。原版1306条能力分布1026/122/158。mode1需能力2，mode2需1或2；未证实单一家具的具体公共图案许可/解锁条件。

ItemRemakeCommonPattern原版220条，ItemRemakeCommonPatternCategory原版12条，90466AFD经英文label CRC关联11个非None分类各20条，保留5AEBBFB5资源名、8FB1ED85原始编号及A6B1A7FD/B7CCCD84两个未具名颜色CRC字段。目录覆盖不等于图案授权。FgRemakeFence原版79条、10个FD9AF1E1候选道具ID，C019A854变种索引0..7、34E5BFBD场景对象候选ID；79/79匹配ItemParam且79/79匹配其ItemRemake引用，9种8项、14756 ItemFenceIce 7项。10组ID 3402/4357/5207/5208/11711/11712/12894/14756/14758/14759；原版字段的实际场景转换消费者仍待闭合，未标记实机可用。

01AE4840读取选择器A数量后按参数0走相邻04BC02E8映射，1..7读ItemRemake 924C8D08/8331E771/3ACA3C99/A1CB3383/1830E86B/094D8212/B0B659FA，返回<11或0；具体业务语义未确认。下一轮追C54EAAD9的十一项枚举及该组字段消费者。01AE4B30/01AE4C0C在01AE4D10及01AE5024资格下读取参数地址+2低10位、累加并上限999，不能认作改造色号。

a29b405新增V1.8，a66b66f接入同一原版ELF+BCSV构建。实际[46225521127](https://github.com/969981/ACNH_Resources/actions/runs/46225521127) success；artifact [15294789599](https://github.com/969981/ACNH_Resources/actions/runs/46225521127/artifacts/15294789599)，3895837 bytes，SHA256 92110c8a691e23d7e2c779dbdab5fa92b6283d19cb56d7a7c455719dbdd9cfb2；SQLite SHA256 38d858eca93b4c400259dc12211f3a5a1ff3e37a87c138ee1f33a30d68c507a3。新增remake_ability_domain 3、remake_ability 1306、common_pattern_category 12、common_pattern_catalog 220、fence_variant_candidate 79；1785条原版改造引用全部关联，SQLite integrity/foreign_key检查通过，旧SDK 328、新SDK1353向量各自通过，enabled仍0。SKU未生成，未独立解压复核、未正式Release、未实机验证，生产商城/机器人未修改。


## 20. 第十五轮：十一项颜色属性、主体与图案双索引及 ItemVariantCore V1.0（2026-11-29）

7768921的[46225754209](https://github.com/969981/ACNH_Resources/actions/runs/46225754209) success。01AAD464比对C54EAAD9（W27在01AAC910构造），01AAD4A4读取u32，01AAD4CC/01AAD4E4调用01A890E0/01A895B0，边界11，01AAD59C写04BC02E8表。01A890E0的原版英文11项字符串表VA04A1E688，01A895B0通过GOT04BC01D0+0x80得到日文表VA04A1E760。bac5fd7的46225844943提取成功但初始命名域反了，46225977801实际因KeyError 3751981041失败；c04b023修正英文/日文域，[46226008478](https://github.com/969981/ACNH_Resources/actions/runs/46226008478)通过。枚举0 None/なし，1 Warm/暖色，2 White/ホワイト，3 Yellow/イエロー，4 Orange/オレンジ，5 Red/レッド，6 Pink/ピンク，7 Purple/パープル，8 Blue/ブルー，9 LightBlue/みずいろ，10 Green/グリーン；C54EAAD9全1306行CRC匹配。这个是颜色属性域，不是所有家具具体颜色变种名称。

01AE4840按主体索引0从C54EAAD9枚举表取值，1..7读924C8D08/8331E771/3ACA3C99/A1CB3383/1830E86B/094D8212/B0B659FA；01AE4560按普通图案索引0..7读9938D8A6/20C3034E/31BE6937/8845B2DF/1344BDC5/AABF662D/BBC20C54/0239D7BC。01AE43F4优先普通模式0的图案非零属性（原版模式3归一化0），再主体非零属性，最后ItemParam的DAT_05326D18/+8映射（未恢复源字段）。本轮不把这些属性命名为实际可售颜色名称。

01AFE3E0/01AFEEF4/01AE3A80确认主体ReBodyN及普通图案ReFabricN，模型stem来自ItemParam 48EF0398；模式1/2使用ReFabric0并另行覆盖。01AFEE38验证B非零、能力2、mode1、归一化索引<220；01AFF000从公共图案读取5AEBBFB5资源名。模式1写入可容纳255但220..255无该目录资源。原版mode2读取路径默认范围100，特定运行时状态上限108（注意是排他上限，之前setter可产生108，读写边界仍需复核）。不生成公共图案/自定义图案SKU。

5caf809新增Scripts/acnh303_item_variant_core.py，9fb2505接入联合CI，9e37bf9追加图案颜色属性及非零优先规则。实际[46226061430](https://github.com/969981/ACNH_Resources/actions/runs/46226061430) success，artifact [15295378424](https://github.com/969981/ACNH_Resources/actions/runs/46226061430/artifacts/15295378424)，2837343 bytes，SHA256 b3f04975d915957231db9382091f1990854c4f5c69d049f2854778e255cc3837；SQLite SHA256 ef87330522fa03ee622cf8feb31d061c37a9238f9459358b129bd60f7025d6db。独立数据库item_variant.sqlite3包含1741家具参数类型且有关联的父道具、排除479（照片特殊路径/空模型/零选择器等）、1262候选父道具、13056普通组合候选、13054 Layout文件名匹配、13054已有PNG文件名匹配、2两者都缺失、0多Layout冲突，46838源文件引用（含模型与图标），10448主体颜色属性槽及10448图案属性槽。用git ls-tree HEAD精确路径和blob SHA核对，未独立解码PNG/BFRES，PNG目录可能含CDN。普通组合是静态候选，不证明游戏合法组合。所有SKU启用为0，runtime_verified=false，pixel_verified=false。V1.8能力数据库保留。

01AE3210与01AE3BC0另外分别读取两条0..14范围的u8通道；主体字段83..98、图案字段101..102及104..117，共32项，按各自索引选两字段。6bde322追加完整32字段（补1B98FDF8）、remake_selector_channels 预期1306×16=20896行、缺图具体名单、排除原因、Babybed 56组合断言；此增强版本待实际CI验收，当前通过产物仍为46226061430。通道的15项名称及原版回退优先顺序需要后续验证。未正式Release、未独立解压复核、未实机验证，商城/机器人未变更。
