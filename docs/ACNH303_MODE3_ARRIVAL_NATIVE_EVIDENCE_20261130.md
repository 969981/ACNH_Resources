---
title: ACNH 3.0.3 Mode3 requests, backend selection and arrival EventFlow evidence
date: 2026-11-30
status: static-partial
runtime_verified: false
callback_verified: false
---
# Mode3 与远方岛屿原生状态研究（2026-11-30）

本轮直接读取 3.0.3_Unpack 的 Ghidra C 导出、解包 EventFlow JSON 与原生 Arrival XREF CI 日志。不是本轮重新反汇编 ELF；不提升历史 E2 证据为 R2，不调用游戏函数，不修改生产指针表。限定自有设备及岛主同意的正常游戏测试。

## 地址约定、证据与修正

Ghidra VA = Main RVA + 0x100000。SaveDataMgr 根 Main RVA 0x5474040；FieldSystem 根 Main RVA 0x509D040 是另一对象，尚未证实二者后端同址或同步关系。参考 [跨岛派送指针与Native交付链](Native-Pointer-Research-3.0.3/10-跨岛派送指针与Native交付链.md) 与 [FieldSystem 所有权](Native-Pointer-Research-3.0.3/35-FieldSystem与原生物品网格数据所有权.md)。

| Main RVA | Ghidra VA | C blob SHA | 本轮直接观察 |
|---|---|---|---|
| 0x2603140 | 02703140 | 2fe798fd46facf00a99389d682b9fe2a37c94572 | TLS 上下文、Prepare Thread/SceneLoad 字符串、mgr+0x508==0 检查；不是创建分派入口 |
| 0x2603290 | 02703290 | fba016f580961bb530621342bc29b4e52275a147 | 多位请求控制的分配、构造、登记与失败清理 |
| 0x2603058 | 02703058 | a35e5528ef23fe262444f79625d42b0014e2cfbd | 顺序检查三个状态字节的 bit1+bit2 |
| 0x26052B0 | 027052b0 | 985462ec6a6aabbe22e8550507fdb1afaf117dab | 注销、析构、清空三槽，五字节低两位清除 |
| 0x262B5FC | 0272b5fc | b90db4c5548afee3b57e48d99a896004b25fdfdf | 返回 slot+0x38 |
| 0x262B60C | 0272b60c | 895cbd00092eead9bffc77fcf8baec8abdc54002 | 分别释放 +0x10/+0x18 以及各视图 |

Ghidra C 目录：../derived/3.0.3/ghidra12.2/c/；分片为 VA 的倒数第三、第四个十六进制字符。02703290 存在 type propagation warning，02703058 存在 unreachable block warning；以下是 D1 静态候选，原指令/CFG 仍需交叉确认。

## 五位请求掩码（D1）

| mgr+0x508 掩码 | mgr 状态 byte | 关联分配/槽 |
|---|---|---|
| 0x01 | +0x50C | FUN_026FD710 |
| 0x02 | +0x50D | FUN_026FE430 |
| 0x04 | +0x50E | storage+0x190 |
| 0x08 | +0x50F | storage+0x198 |
| 0x10 | +0x510 | storage+0x1A0 (历史研究 Mode3) |

02703290 先调用 027052B0 清理，依次检查请求位；登记成功设置对应状态 byte |= 2；返回前按请求位设置 byte |= 1，即使失败路径也会经过该尾部。027052B0 对五个状态 byte &= 0xFC，因此它仅清低两位，并非整个 byte 清零。bit2 写入者及业务含义尚未确认。历史 0x2604FC0 原始 STRB 只能与 C 的 OR 2 交叉支持，不可独立推出 ready。

02703058 选择逻辑：
```cpp
if ((flag50E & 6) == 6) return {0, true};
if ((flag50F & 6) == 6) return {1, true};
if ((flag510 & 6) == 6) return {2, true};
return {0, false};
```
返回 2 是该 selector 的索引，不等于历史 Mode3 名称。不能由该 selector 推出当前生效的 FieldSystem 场景；调用者/对象绑定待证。五个请求位也不是五个已命名互斥业务枚举。

## Mode3 所有权与 FieldBase

历史链 mgr -> storage(+0x10) -> slot(+0x1A0) -> primary(+0x10)，FieldBase 候选 primary+0x1E728。02703290 C 显示该分支请求 bit4，slot 大小 0x40，两个 0x14C618 分配，分别保存 +0x10/+0x18；发布 slot 后设置 flag510 bit1；0272B60C 分别释放两个 auxiliary 和视图。0272B5FC 返回 +0x38，历史 +0x30 virtual 返回 +0x20。不能将 primary 当 active scene；不缓存跨 epoch 指针。Native 字段与旧 Heap 区域别名仍需实机。

## EventFlow 直接证据

| 解包 JSON（UnPack/1/EventFlow） | blob SHA | 节点 |
|---|---|---|
| Demo_MainFieldLandingNet.json | 790f90b8c3c3d270853e9b43012c1481790b5081 | 7 IsMyVillage: 0→8,1→35；22 IsMyVillage: 0→21,1→24；33 cStartArriveDemo→37；38 cArriveVisitor→null |
| Demo_IdrAirPortArriveVisitor.json | 2d6c80fd4c92bff469aca0f7b342eff3fcd0173d | 20 cArriveVisitor→null |
| System_Network.json | c08bdd7f095a80432eff42572de4b4e5ab78ee05 | 7 NetIsDemoPlayer:1→4；6 cSaveSuccess→2；20 cSaveFailed→2；21 cSaveDone→null |
| SNPC_dod_30_Airport_DepartVisitor.json | b775e1c86a960b8931de703606f0517a9c4b7d65 | 0 NetEnterVillage→null |

NextStep 是跨流程 action，不是专用抵达标志。图 terminal edge 不证明运行时控制权恢复。

[CI 46434197439](https://github.com/969981/ACNH_Resources/actions/runs/46434197439) / job 141901672894 实际日志：success，control_verified=true，Build ID ff1d1c05670db6021c85b624a710b96300000000000000000000000000000000；IsMyVillage、NetDemoNextStep、NetIsDemoPlayer、NetEnterVillage 各1个 factory candidate，共4 constructors，vtable_store_candidates=0，callback_verified=false，runtime_verified=false。候选来自哈希记录+重定位，不是最终 callback。现有脚本 Scripts/acnh303_arrival_native_xrefs.py 线性窗口会在条件分支清空寄存器、调用清 caller-saved；零命中不证明不存在 vtable。

## 下一阶段证据门槛（10 项）

| ID | 目标 | 状态/验收 |
|---|---|---|
| M3-01 | Mode 真实业务语义 | 五位结构 D1；追请求位写入者、跨场景对照；禁止把位编号当官方枚举 |
| M3-02 | 0x2603140 | D1 修正；0x2603290 原始 CFG/分配与失败分支重新验收 |
| M3-03 | +0x510 | bit0/1 D1、bit2 待写入 XREF，确认清除及读者 |
| M3-04 | Current Field Resolver | 0x2603058 selector D1；追其调用者到 FieldSystem owner，确认活动场景 |
| M3-05 | IsMyVillage | 1 factory candidate；构造器、地址点、虚执行函数、返回值闭环 |
| M3-06 | NetDemoNextStep | 1 factory candidate；追 Step 参数解码、状态写入与消费者 |
| M3-07 | Island identity | 比较独立 home/target/current 身份摘要及 session/scene；不记录原始 NID/Dodo |
| M3-08 | Primary/Secondary | 双分配释放 D1/E2 历史；区分读写/快照职责、活动绑定 |
| M3-09 | 生命周期 | 自有设备/获同意岛屿，正常开门、搜索、飞行、抵达、断线、返航；至少三次重启 |
| M3-10 | FieldBase | 同 epoch 前后 owner double-read、四域校验、只读对照旧 Heap；禁止未知即有效 |

建议状态机将 network established、save backend ready、current field resolved、target identity matched、local controls ready 独立记录。任一缺失/歧义/epoch 变化返回 Unknown，不允许自动派送继续。当前无实机捕获，未闭合真实回调或岛屿身份，也没有重新验证本轮 opcode；不改变生产状态机。

## 第二阶段：Arrival method artifact 回读与身份比较（2026-11-30）

[Run 46435289552](https://github.com/969981/ACNH_Resources/actions/runs/46435289552) completed/success，job 141905530165 实际日志 hash selftest 8/8、focused vtable address points 4/4；[artifact 15385508771](https://github.com/969981/ACNH_Resources/actions/runs/46435289552/artifacts/15385508771) 实际下载 66786 bytes，SHA256 8225911d32d7e46909442a210485f557dc8768ab449d0807e4860bfa67ee4789 与 GitHub digest 相同。arrival_methods.json 三窗口分别 77、551、60 条 ARM64 指令。仍 callback_verified=false/runtime_verified=false，不提升至实机证据。

|名称|address point VA|实质方法候选槽|VA|RVA|
|---|---|---|---|---|
|IsMyVillage|04973408|+30|010417E8|00F417E8|
|NetDemoNextStep|04951EC8|+48|00D6FCA0|00C6FCA0|
|NetIsDemoPlayer|049753D8|+30|01070090|00F70090|
|NetEnterVillage|049521A0|+40|00D72184|00C72184|

IsMyVillage 尾部 VA 010418FC BL RVA 02569430，01041900 MOV W8,#1，01041904 BIC W0,W8,W0，01041910 RET；无效索引 fallback 01041914 MOV W0,#1。即返回 1 & ~helper_result，而非直接返回身份比较值。EventFlow case 映射仍需确认。

[辅助函数 C](../derived/3.0.3/ghidra12.2/c/94/02669430.c) blob efdd525f13ec88c87f014766ba4dcd36565875f0，已与 artifact 的 0x100 原始指令窗口前缀核对。helper 以玩家索引调用 VA 025830C0 获取记录 owner；读取 SaveDataMgr 根 RVA 05474040，mgr+453 bit0 选择 storage 首槽或 storage+130，再调用 vtable+38。比较双方记录首 u32；根据记录第二字段低 16 位是否为零，可能进一步比较 +4/+12 的两个 u64 和 +20 u32。存在 owner 缺失返回 false、玩家记录首 u32 为零返回 true 的分支，以及成对虚调用保护记录访问。不能把 helper 真值直接解释为已抵达、或把 storage+130 与 Mode3 storage+1A0 等同。尚未恢复 active FieldSystem owner，也未识别身份字段的原版类型名。不要记录原始身份值。

NetDemoNextStep VA 00D6FCA0 完整窗口确认字符串解析：cSaveSuccess=0、cSaveFailed=1、cSaveDone=2、cStartArriveDemo=3、cArriveVisitor=4、cLeaveVisitor=5、cSeeOffVisitor=6。索引是内部 parser/dispatch index，不是网络 session 状态值。原生 BR 位于 RVA 00C70220，byte table RVA 04069C1C，基准 RVA 00C70224，目标=base+4*table[index]。目前旧 artifact 未含 table 原始字节，不能按代码布局猜测 case 到 handler 的对应关系。已观察若干 handler 访问 session+380、+3D0、+3E8；需先解析真实跳转表并追踪消费者才能命名。Action+F0、+B0 写入 1 的路径属于 action 本地字段，不能独立推导抵达成功。

M3-011/012/015/017 增量：[扫描器 commit f0e9244](https://github.com/969981/ACNH_Resources/commit/f0e9244ecf1b76d400a947f6a7692a3fcb3cb98a) 添加 matched 原始七字节跳转表、直接 B/BL 调用者（selector/thread gate/constructor/cleanup/identity helper），以及全 text scalar unsigned-immediate STR 与 mgr+508..510 重叠候选。字段偏移相同不等于 owner 同一；尚未覆盖计算地址、pair/vector/atomic stores、间接调用及跨过程 provenance。新扫描器已提交，原版执行结果尚待回读。保持 production_eligible=false；不修改 SysBot 正式逻辑。

### M3-011/012/015/017 专项原版执行结果

[Run 46436134267](https://github.com/969981/ACNH_Resources/actions/runs/46436134267) completed/success；job 141908496174；[artifact 15386254653](https://github.com/969981/ACNH_Resources/actions/runs/46436134267/artifacts/15386254653) 实际下载 143027 bytes，复算 SHA256 62f71b0f17c053fc5ef9127ef3fc5b52a4fd50f0e24a1353ee982bbd2c9024f6 与 GitHub digest 一致。mode3_step_dispatch.json 原始 table bytes 00 24 4e 55 6f 7c 97，完整 7/7 case 映射：

|Step|index|Main RVA|
|---|---:|---|
|cSaveSuccess|0|0xC70224|
|cSaveFailed|1|0xC702B4|
|cSaveDone|2|0xC7035C|
|cStartArriveDemo|3|0xC70378|
|cArriveVisitor|4|0xC703E0|
|cLeaveVisitor|5|0xC70414|
|cSeeOffVisitor|6|0xC70480|

cStartArriveDemo 检查 session+380==0xF，之后经玩家索引检查走请求辅助函数 RVA 0x1CB1DF0。cArriveVisitor 在 session 存在且 +3D0==4 时清零 +3D0（VA D7040C）；不等时只读，不清零；共同尾部 action+F0=1/+B0=1，不等于抵达成功。cSaveDone 与其共用比较/清除逻辑但比较值为 2。cLeaveVisitor/cSeeOffVisitor 走不同参数构造并共享调用 RVA 0x2817D90 路径。以上不命名未知 session 字段。

全 text 直接 B/BL 候选 223：selector 32、thread gate 2、constructor 3、cleanup 2、identity helper 184；重叠 scalar STR 候选 1834，局部窗口 62。偏移命中不是 manager 归属证明。

| Main RVA | Ghidra VA | 字节/行为 |
|---|---|---|
|0x25EEA88|0x26EEA88|08401439 STRB W8,[X0,#0x510]；前序 TBZ request bit4、LDRB、ORR #4；后续 request=0、+511=0 |
|0x25FD314|0x26FD314|68421439 STRB W8,[X19,#0x510]；同类 ORR #4 后清 request；所在 C 路径先设置 request=2，bit4 运行可达性未证 |
|0x2603010|0x2703010|68421439 STRB W8,[X19,#0x510]；AND #0xfffffffb 清 bit2 |
|0x2603034|0x2703034|STR W8,[X19,#0x508]，新请求 one-hot |
|0x2604FC0|0x2704FC0|ORR #2 后 STRB，构造登记分支 |
|0x2605244|0x2705244|ORR #1 后 STRB，请求回写 |
|0x2605544|0x2705544|AND #0xfc 后 STRB，清 bit0/1 |

C 交叉核对：[02702f58.c](../derived/3.0.3/ghidra12.2/c/2f/02702f58.c) blob e30234e7f6bfbb0d5686c51925fbf936dec32b7b：在允许的线程/状态且 request=0 时清五个 byte 的 bit2，request=1<<(param_2<=2?param_2+2:4)，因此 selector input 0→04、1→08、2或更大→10（按原始 CMP/CSEL unsigned 条件；未确定参数业务类型）。[026f9460.c](../derived/3.0.3/ghidra12.2/c/94/026f9460.c) blob 06fb4adcc279e695ed955a60b8f562a57f78ac32 尾部也按 request 位 OR 4 后清请求；该路径显式请求 2，不能证明 Mode3 实机走此支。26EEA88 尚待恢复函数边界和调用上下文。Bit2 可暂称请求完成回写候选，不是地图 ready，尤其构造返回值/失败路径仍需确认。M3-012 原始置位和清除点已定位，M3-011 非穷尽，M3-015 32 直接调用点待对象绑定。仍 runtime_verified=false、production_eligible=false。

## 第三阶段：Session +3D0 生产者与等待回调

[Run 46436793855](https://github.com/969981/ACNH_Resources/actions/runs/46436793855) success, head 129b710ff0788c250f1793e0b3ad8394897de546。[Artifact 15387775255](https://github.com/969981/ACNH_Resources/actions/runs/46436793855/artifacts/15387775255) 实际下载 373363 bytes，复算 SHA256 d234b18ce7190fb12a54943d95ba296febbf968cd71b3331a1315e8b4d2aa96d 与 GitHub digest 一致。arrival_session_writers.json 1295 个 STR/STP 重叠候选，局部立即数4仅1个候选（不是穷尽所有赋值路径）。

|Main RVA|原生行为|
|---|---|
|1C599E0|MOV W8,#3；STR W8,[X0,#3D0]；随后检查+3E4|
|1C59A1C|读取+3D0，返回与3不等|
|1C59A40|88008052 08d003b9 c0035fd6：MOV W8,#4；STR W8,[X0,#3D0]；RET|
|1C59A4C|读取+3D0，返回与4不等|
|C7040C|已证 cArriveVisitor/cSaveDone 匹配后清零|
|1C419B0|候选构造器 STR XZR,[X19,#3D0]，同时清相邻+3D4|
|1C6590C|消息处理窗口：session+380属于0x13/0x15且+3D0==3时清零|
|1C659E8|消息处理窗口：MOV W9,#2；STR W9,[X8,#3D0]；先前比较1但两条分支均到达写2，不能定义为仅1→2|

NetWaitDemo 候选方法 RVA C87DE8：从 online owner RVA 527D558→+10 取 session，读取+380、+3D0、+3D4、+3D8，以及 machine+472/+476 等；C87F20 检查+3D0与1不等，C8801C比较2，C88000置 action+B0=1。尚未核对 Kind 字符串/跳表，不能把每条分支命名为具体演出。构造器清零及其他流程清零说明单一+3D0==0没有抵达特异性。set4/poll4 的 X0 owner 仍需调用/重定位绑定；不能从唯一立即数候选推导唯一生产者。

新增扫描器 [06aa482](https://github.com/969981/ACNH_Resources/commit/06aa4824c310ba5d151417fddde405c97f818ace)：认证 set4 的全部12字节；收集 set3/poll3/set4/poll4、消息处理、NetWaitDemo、manager completion 候选的直接 B/BL 和相对重定位引用；保存完整局部窗口及邻接表，输出 arrival_wait_bindings.json。邻接表不自动等于虚表，尚无 runtime owner 证据。新 CI 结果需回读，不修改生产状态机。
## 第四阶段：Set4/Poll4 注册与 NetWaitDemo Kind 解析

[Run 46437193989](https://github.com/969981/ACNH_Resources/actions/runs/46437193989) success；[Run 46437541446](https://github.com/969981/ACNH_Resources/actions/runs/46437541446) success，后者 artifact 15387806318 561622 bytes，实际下载并复算 SHA256 810ec6c25de253c5c5269e86027f32b86abc70843d986afab811c7149346d61f，9份JSON均解析。Set4/Poll4 3对，Set3/Poll3 2对，目标直接 B/BL 0；不代表无间接调用。以下为 Main RVA：
|组|Set3|Poll3|Set4|Poll4|
|---|---|---|---|---|
|A|未证|未证|4955BA8|4955BB8|
|B|4956168|4956178|49561C8|49561D8|
|C|49566E8|49566F8|4956748|4956758|
每条指针后有8字节0；间隔0x10，暂称回调描述记录，不断言 C++ ABI 或角色。Poll4 的谓词为 field!=4，不是 field==0；异常退出也可能满足谓词。

原始 NetWaitDemo Kind parser RVA C879A8..C87DE8（exclusive），逐字符比较/NUL与整数写入确认 cStartSave=0、cEndSave=1、cVisitorArrive=2、cEnterDream=3、cExitDream=4、cStartGym=5。未识别字符串可保留调用者初始化的0。NetWaitDemo 实质方法 RVA C87DE8，重定位槽 RVA 4853710。读取参数后调用 parser，CMP #5，BR RVA C87E54，表 RVA 4069C84，base C87E58，六个无符号 byte offset，target=base+4*byte。该枚举独立于 NextStep 和 Session 状态。新扫描器 [6b1be8f](https://github.com/969981/ACNH_Resources/commit/6b1be8ff990bd7ae8eb99fa87fa372b8b6ae7dd0) 校验六条原始 NUL 字符串、跳表及三组32字节回调描述记录，CI 46439615787 待回读。

Mode3 完成回调真实入口 RVA 25EEA60（之前 25EE9A4 实为 RET）：先 LDRB mgr+511，零直接 RET；非零读取 request mask +508，按各请求位对 +50C..510 OR 4，然后清 +508/+511，以 mgr+458、w1=0 tail B 3DBB160。入口 RVA 25EE9C4 先清 +511 后向受锁队列登记含 mgr+4E8 指针的记录；尚未确认 +511 的全部写入者、任务成功与失败语义。故 Bit2 是完成回写候选，不是构造成功或场景 ready 的独立保证。保留 runtime_verified=false、production_eligible=false。

## 第五阶段：回调表真实边界、流程计数与完成门禁

[Run 46439591212](https://github.com/969981/ACNH_Resources/actions/runs/46439591212) success；artifact 15387858693 实际下载 711568 bytes，SHA256 0e5fcd4ca4f79d84e43fc859305615ebcbe354f0addd176c348632fef45350b3 与 GitHub digest 一致。arrival_callback_tables.json 有196个独立方法地址、34个代码地址形成候选、0个精确数据重定位引用。连续16B shape 扫描范围重叠，不作真实数组边界。

关键修正：代码窗口直接证明 +3C8 保存流程记录表首；+3D4 是该表记录数候选，+3D8 是记录索引候选，不是玩家数。RVA 1C437BC..D0 将表 49556E8 写入+3C8、清+3D8、以64位0x100000000同时写+3D0=0/+3D4=1。RVA 1C43818..1C43828 LDRSW +3D8、ADD table,index,LSL#5、LDP [record+10]；NetWaitDemo RVA C87EC8 的 stride 0x20 和 C87FEC 的 count-1 比较与此相符。三个含 Set4/Poll4 的真实表首/计数由初始化路径直接给出：
|表首RVA|记录数|排他末端RVA|Set4/Poll4零基记录索引|初始化证据|
|---|---:|---|---:|---|
|49559C8|22|4955C88|15|1C453A4..1C453B8：+3C8=table, +3D0=0, +3D4=22|
|4955F48|27|49562A8|20|1C45C24..1C45C5C：+AA0!=3 分支|
|4956548|23|4956828|16|1C469D4..1C46A14：+AA0!=3 分支|
末端恰为同一选择路径的另一表首，支持边界。另一路 +AA0==3 分别选择 4955C88/17、49562A8/19、4956828/14；首组分支 RVA 1C45270..1C45288。3组表角色及32B record第二字的精确 ABI 尚未证实。Set4 与 Poll4 分别占 record+0/+10，两个调整字段为0；不把它们视为任意可调用的游戏接口。+3D8 的完整更新语义与间接调用 receiver 仍需验证。

[Run 46439615787](https://github.com/969981/ACNH_Resources/actions/runs/46439615787) failed：新增代码局部 raw 字节变量覆盖 decode 返回的 raw 读取函数，ptr(q)→matched→raw(a,n) 触发 TypeError。修复 [de6b070](https://github.com/969981/ACNH_Resources/commit/de6b070689b365fca74730dbb745d00e53e3c753)，改用 pair_bytes，并保留原始严格字符串/表/重定位门禁；新增 +511 重叠整数 scalar load/store、manager callback B/BL 与重定位候选扫描，输出 mode3_completion_gate.json。完成回调前8字节认证；排除间接及派生地址的覆盖限制明确。新 [Run 46440292061](https://github.com/969981/ACNH_Resources/actions/runs/46440292061) 尚待回读。+511 真正置位者未确认，实机及生产逻辑不变。

### 第五阶段专项 CI 回读：Kind 6/6 与完成门禁生产者
[Run 46440292061](https://github.com/969981/ACNH_Resources/actions/runs/46440292061) completed/success，job 141923180343，artifact 15388699087 实际下载并复算 SHA256 28e5568f59d418bb10fe54a3f0f301acd11ac047b04c844cdf5aba3b37766e67，与 GitHub digest 一致。ZIP 含12份JSON。Kind 跳表原始 00 20 37 3E 48 52，六字符串与三个32B回调对均通过。
|Kind|index|目标 RVA|
|---|---:|---|
|cStartSave|0|C87E58|
|cEndSave|1|C87ED8|
|cVisitorArrive|2|C87F34|
|cEnterDream|3|C87F50|
|cExitDream|4|C87F78|
|cStartGym|5|C87FA0|
VisitorArrive 分支先取 owner+10；NULL 跳本地 action 完成尾部，非NULL设 W10=0 后进入共享 C87FD4：machine+476<2 则完成；否则比较 U32(+3D8) 与 U32(+3D4)-1，相等时保留 W10=0（继续等待），不等时 W10=1（完成）。不能把 action 完成理解成远方岛屿已抵达，更不能把不等直接视为成功。此处是该机器码逻辑的静态归纳，角色/异常路径仍需实机对照。

Mode3 +511: 全 text scalar overlap 7115（store 750），直接 B/BL 3116（notify helper 3111、backend construct 3、request prepare 2），不是已证 manager 的访问总数。实际在 RVA 25EE994 找到 gate 写1，完整短函数入口 25EE978：保存 X0 到 X19，25EE988 BL 2603290，25EE98C MOV W8,#1，25EE990 AND W0,W0,#1，25EE994 STRB W8,[X19,#511]，25EE9A0 RET。无条件写1并返回构造函数低位，故 gate 表示构造调用已返回，而非成功位。25EE494 STRH WZR,[X19,#510] 同时初始化 flag510/511；25EE9E0 和25EEA94 分别清 gate。完成回调按 request mask 置 bit2 并清 request/gate；构造失败也可能到 gate=1，因此 bit2 不独立证明成功，选择器仍需 bit1。尚无完整异步任务调度器及实机时序，且扫描不覆盖计算地址、间接及原子/SIMD写入。runtime_verified=false、production_eligible=false。

## 第六阶段：FlowRecord 122条与原生调度器 ABI

新增解析器 [6d9004d](https://github.com/969981/ACNH_Resources/commit/6d9004dbcaa4700f3b6b0b6f6c8283baee5714ff)，[Run 46440954564](https://github.com/969981/ACNH_Resources/actions/runs/46440954564) success；artifact 15390280075 实际下载 1317802 bytes，独立复算 SHA256 5fa96ee0f8750b2890c8ef8120035e2aae03c9348d3310e92b8bafd9768dac3a 与 GitHub digest 一致。解析 arrival_flow_records.json，六表122条记录、244个代码描述符、104个独立方法、52种回调对；244个第二字均为0。三套 Alt 表均不含 Set4/Poll4。表名为研究标签，不代表官方角色或业务名称。

|表|首RVA|数量|Set4/Poll4索引|
|---|---|---:|---|
|A|49559C8|22|15|
|A-alt|4955C88|17|无|
|B|4955F48|27|20|
|B-alt|49562A8|19|无|
|C|4956548|23|16|
|C-alt|4956828|14|无|

原始调度器：A RVA 1C453F4，B poll RVA 1C45F04、next entry RVA 1C45F6C，C poll RVA 1C46A90、next entry RVA 1C46B00，另有 short flow RVA 1C437EC。A 路径 RVA 1C45420..44：LDRSW index; table+index*32; LDR X9,[X19,#3C0]; LDP X8,X10,[record,#10]; ADD X0,X9,X10,ASR#1; TBZ W10,#0; bit0非零则 LDR vptr,[X0] / LDR X8,[vptr,X8]; BLR X8。由此确认第二字高位为有符号 this adjustment（右移1），bit0 选择间接虚表路径；第一字为直接函数地址或虚表偏移。此为 ARM64 成员回调描述符 ABI 形状，不声称官方类型名。重要：receiver 来自 +3C0，而非直接使用持有 +3C8/+3D8 的 X19；Set4 的 receiver+3D0 与 EventFlow 所取 OnlineOwner+10 session+3D0 是否同一地址仍需证明。

Poll 返回0：留在当前记录；返回1：index++，小于 count 时清 +3D0/+3DE，再取下一记录的第一描述符执行；达到 count 走结束分支。其他非零：清表与index，单独处理返回2（B路径转状态0x26）；不把2命名为全局错误码。+3DC 每次更新加1，+3DE 非空表轮询时加1并在推进下一记录时清零，暂称更新计数/当前记录轮询计数，非真实时间。A poll call 1C45444 / next entry tail BR 1C454B4；C 同类；B 为 BLR 后继续尾部。正常三表抵达回调下一条均为 1C557C4/1C557D0，后续剩余记录均为6条（包含紧邻一条，不能当作完成点），即 22-15-1、27-20-1、23-16-1。Alt 分支不含该回调，不能将缺失等同异常。后续须核对 +3C0 对象发布及与 OnlineOwner+10 的同一性、104个方法业务分类、表终结转换及控制权恢复。保持 runtime_verified=false、production_eligible=false。

## 第七阶段：JoinGame 抵达后的六步与 Receiver 静态闭环

回读 [Run 46441223600](https://github.com/969981/ACNH_Resources/actions/runs/46441223600) 成功产物 15389388299，实际下载1430203 bytes，独立计算 SHA256 44c57f22bd7346818fe0e95cfee6d62954ef39ba4b8c91fae70b034d00380171 与 GitHub digest 相等；ZIP 14份JSON。依据并行研究《跨岛飞行与远方岛屿抵达判定》原版状态注册记录，A/B/C分别为 cJoinGame(0x0F)、cHostAcceptNewVisitor(0x13)、cVisitorAcceptNewVisitor(0x15)。三套主表状态4之后均有六步，原始回调地址（Main RVA，enter/poll）逐条从 arrival_flow_records.json 读取：

|相对步|JoinGame|HostAccept|VisitorAccept|
|---|---|---|---|
|1|1C557C4/1C557D0|同左|同左|
|2|1C559B4/1C559B8|同左|同左|
|3|1C598B8/1C598E4|1C597F8/1C597FC|同JoinGame|
|4|1C54E24/1C54E2C|同左|同左|
|5|1C59B30/1C59B5C|1C59A70/1C59A74|同JoinGame|
|6|1C56064/1C56068|1C56470/1C56474|同HostAccept|

实际读取 arrival_callback_tables.json 初始化窗口：1C4199C STR X19,[X19,#3C0]，即 receiver 初始化为自身；arrival_join_completion.json 的 owner_publish 窗口 1CBC614/628 设置分配大小0xAC0，1CBC634 BL 1C41828，1CBC638 STR X21,[X19,#10]。和先前原版 C (01dbc4e8.c) 与 root GOT 04AB27D0 对账，支持同一 Session 静态对象链；不排除运行时重绑定，未做真机观测。

JoinGame 后六步原始方法窗口分析：
1. 1C557C4 为短返回；1C557D0 依据AA0==3选择hash 0xC0A38BC3或0xD0E53F94，遍历注册链并解析玩家索引，1C55950调用 RVA 2817D90，bit0为0返回0；成功进入另一间接调用并返回1。是演出请求/参数提交路径，不命名为演出结束。
2. 1C559B8 检查全局字节门禁、对象+330→+8==4、注册hash及1CA7080；满足路径后1C55AB8调用1C535C0再返回1。[01da7080.c](../derived/3.0.3/ghidra12.2/c/70/01da7080.c) blob 462d4e1b142fa9055034c262c248c1fd9189d983 检查多个任务/记录并可清理字段，非纯getter。[01d535c0.c](../derived/3.0.3/ghidra12.2/c/35/01d535c0.c) blob f801c083fba933779f70673ce5d71e87f9f02b29 清理Session+A5C/A90，部分路径调用资源辅助方法。不能直接当玩家控制锁。
3. 1C598B8 设置参数0x10调用1C66F58(receiver+260)，poll 1C598E4读取byte+264。
4. 1C54E2C 调用receiver+968辅助函数，再读+9C4；3→1，4→写+3E8=0x1E并返回2，其他→0。
5. 1C59B30 与第3步调用同一helper但参数0x15，poll 1C59B5C读取+264。[01d66f58.c](../derived/3.0.3/ghidra12.2/c/6f/01d66f58.c) blob b8659315b33b7d5058ff00ddc7ad3c2682c87b5a 证实两参数分别设置receiver+260为0x11/0x16、清+264，并存在原版请求队列路径；本研究不构造或发送消息，+264置位者仍待确认。
6. 1C56068 为终止谓词，普通/备用分别调用281A000/281C3B0。实际读 [02930ce0.c](../derived/3.0.3/ghidra12.2/c/0c/02930ce0.c) blob d81edfdf9a96af84253c558714148fb5076ec7ab：检查全局门禁及请求对象字符串状态，更新请求对象+9C、+B8及+BC..CC，返回是否接纳。故末步成功不等于演出实际结束；原版末步会清全局对象+43C bit3，具体 root 与生命周期待证。

新增扫描 [f00ee58](https://github.com/969981/ACNH_Resources/commit/f00ee58bbe47ba6e508677180b0e82c7521a9a3c)：对三个主表共18条后续记录、receiver publication、完成谓词GOT 04AB27F0 相对重定位、+43C scalar access候选及九个专项窗口建立独立 arrival_post_completion.json，含已知清除指令正向对照。偏移重合不是对象证明，扫描非穷尽；新CI结果待回读。保持 runtime_verified=false、production_eligible=false。

## 第八阶段：MainField/CloudIsland 名称与共享过渡位

[Run 46445413252](https://github.com/969981/ACNH_Resources/actions/runs/46445413252) completed/success；artifact 15389933556 实际下载1815383 bytes，本地复算 SHA256 f9c5d46cf38b5e3aaef4773e64fb1efb7a0fa99f948e8fbcfe8d6ec3ad67ecf5，与GitHub digest一致，16份JSON。arrival_demo_lifecycle.json 扫描39477个ASCII字符串，命中12处，0x6622BD46=MainField（7处）、0xDB5D97B8=CloudIsland（5处）。两名称与末步helper hash一致；名称匹配不独立证明完整注册关系或AA0枚举。GOT RVA 04AB27F0 经重定位指向 RVA 0546AA70，后者为动态owner指针槽。即 flags = U32(PTR(M+0546AA70)+43C)（只读研究表达式，NULL/对象变化必须视为未知）。原版 JoinGame step0 1C58D84 对该字段 OR 8，末步成功 1C5644C AND FFFFFFF7，均先读取同一个根并检查NULL。不能将bit3命名为全局输入锁。

对实际 artifact 的1053条global_xrefs本地再筛选（其中200条为该根或GOT的地址形成/读取），要求连续 root load/ADD→dereference→CBZ（跳过store）→LDR W→ORR/AND同值寄存器→STR W 到同一receiver+43C，去重后67条：OR 0x10=24、OR 8=17、AND FFFFFFF7=7、OR 4=4、AND FFFFFFFB=7、OR 2=2、AND FFFFFFFD=6。此模式特意排除中间插入其他指令的路径（如1B753E4），不是全部writer。bit3置位17个、清除7个；清除RVA 1C56050/1C5644C/1C564A8/1C56634/1C566D0/1C63BD8/1C94990。全部是本地已认证指令窗口的保守模式匹配，不证明每条的完整函数/业务归属。偏移扫3161条候选（包含AB1及43C），不可当成owner已验证。

六表终止回调原始地址再次对账：A/A_alt (cJoinGame) 1C56064/1C56068；B/B_alt、C/C_alt (Host/VisitorAccept) 1C56470/1C56474。后者1C564A8也清同一根bit3，因此bit3清除不能区分本机加入与接待访客。新增 [8e96cab](https://github.com/969981/ACNH_Resources/commit/8e96cab5ccd11d1147d726478694786193fa8d6f) 将保守连续模式集成 CI，两个JoinGame写入点为正向门禁，输出 arrival_rooted_transition_mask.json；真实CI结果尚待回读。仍未确认owner官方类型、实际活动场景身份及本地操作锁。保持 runtime_verified=false、production_eligible=false。

## 第九阶段：保存协调器语义修正与 FieldSystem 独立场景目录

[Run 46453444331](https://github.com/969981/ACNH_Resources/actions/runs/46453444331) success；[Run 46453650816](https://github.com/969981/ACNH_Resources/actions/runs/46453650816) success，artifact 15395271259 实际下载1856571 bytes，容器复算 SHA256 30de5d6f4cc6d70587b1c8b512d3620e70cd19ced277d284f4e30c941afeeb5a 与 GitHub digest 一致，18 JSON；arrival_rooted_transition_mask.json 实读67条，六表末步一致；arrival_autosave_coordinator.json 实读31名称候选、8窗口、5直接边。依据并行文档原版构造/状态注册C，0546AA70为自动保存/联机保存协调器根（研究名），大小5E8，主状态+10，掩码+43C。七个idle枚举0,3,9,11,15,18,1D（hex），普通访客0x09，判空或未知不视为ready。撤销此前将+43C bit3作为输入锁的假设。仍是共享保存协调标志。

复核 [01a50970.c](../derived/3.0.3/ghidra12.2/c/09/01a50970.c) blob 9b3cdd3ed25e9f3bfc8c4bb3bdb130e950026ec9 与 [01362994.c](../derived/3.0.3/ghidra12.2/c/29/01362994.c) blob eef85261829fd7269e427e9274a35fdd567f9605。FieldSystem独立于SaveDataMgr：GOT RVA04AB27A8→root RVA0509D040，分配大小4BD0，构造原版名FieldSystem，主地址点VA049933C0。参照第35/36章历史原始CI，01A50A30..01A50AAC VA读取请求对象+8的场景编号 s；s==0使用 FieldSystem+1F8 的指针；其他 s<=0x38 使用 FieldSystem+30+8*s，否则fallback到+30；网格层选择 scene+C8+0x10*layer（layer>7回退0），该记录+8指向ItemLayer对象。原始函数随后调用012E5290执行物品处理，绝非纯getter；只记录目录结构，不调用、改写游戏或网络。该场景编号来源于调用请求，不是全局当前场景，不能用非空目录项证明玩家当前在该场景，MainField类别也不是岛屿唯一身份。

[02703058.c](../derived/3.0.3/ghidra12.2/c/30/02703058.c) blob a35e5528ef23fe262444f79625d42b0014e2cfbd 是SaveDataMgr selector，先检查50E、50F、510的&6，返回0/1/2及valid。它和FieldSystem目录索引是不同语义，当前仍无跨对象绑定证据。32个已知直接selector调用中若干C文件未导出(404)，不猜函数名。新增扫描 [dc82ada](https://github.com/969981/ACNH_Resources/commit/dc82ada8495f8f7e2cff7dfd824af1ba59597b10)：认证FieldSystem GOT、短窗口root引用、32个selector扩展窗口、8个关键函数窗口，输出 arrival_current_field_candidates.json。保留并行新增的3个EventFlow query候选扫描，首次写入409冲突后重新读取当前文件并追加，未覆盖并行成果。新专项CI待回读。仍无active scene、SelfActor控制门禁或实机验证；runtime_verified=false、production_eligible=false。

## 第十阶段：三个 Query 执行槽与参数表

[Run 46454833438](https://github.com/969981/ACNH_Resources/actions/runs/46454833438) success，artifact 15395697423 实际下载1975871 bytes，容器复算 SHA256 dc7beae52ed84ea12e08c3a358ba726d5cc030ceb928b95a3ef7642fa047933c，与GitHub digest一致；19个JSON文件，已解析 arrival_current_field_queries.json 和 mode3_step_dispatch.json。后者确有32个backend_selector调用。Run 46454916673 和46455067276 failure，实际日志 backend selector caller count drift；原因是后续扫描复用 callers 变量，误取其他扫描的结果。并行修改已将数据源改为 mode_report["direct_callers"]；本轮读回确认该修复存在，未覆盖。

|Query|factory VA|最终对象地址点 VA|执行槽|方法 RVA|
|---|---|---|---|---|
|SystemCheckNowStage|115249C|49705C0|+30|EFCFE0|
|PlayerCheckAI|1157A9C|496CD70|+30|EA1450|
|StructureIsExistBridgeSlopeCurrentField|1177B70|4970578|+30|EFCBE4|

三个对象各有基类及参数描述符 vptr 写入；最终主 vptr STR [X0] 的位置分别 RVA1052560/1057B60/1077C30。方法C导出路径尝试404，使用已下载的原始指令窗口而非虚构C。SystemCheckNowStage 在 EFD040 比较索引0x27，EFD04C..50 从48705F8+2D0+8*index 取名称指针，EFD054..60 调用参数descriptor vfunc +18，再与 query+D8 字符串逐字节比对；匹配写入局部索引。40个名称条目的参数表RVA48708C8。PlayerCheckAI 首先检查query+8 context非空、context+2A8玩家索引<=7；EA14C0..D0 迭代0..10，486CDA8+138+8*index取名称，EA14D4..E0同样读参数descriptor；11个条目的参数表RVA486CEE0。参数索引不等于实时AI状态。两个窗口仅展示前段，不能宣称实际状态比较或SelfActor getter已恢复。

BridgeSlope query EFCBE4..EFCC68：读取query+D0的u32，>3直接返回1；BR在EFCC0C，表RVA406A470，基址EFCC10，4个u8 offset。代码调用RVA2A61020、2A61630且X0=0，返回按低位形成case0/1；具体索引映射需原始表字节。此为原版建筑存在性查询，不等于当前场景身份。

新增 [ef1f1a1](https://github.com/969981/ACNH_Resources/commit/ef1f1a15a2e1a4653e750f79f3a9cb553a3b0af6)：校验3个主虚表执行槽，提取有界方法和直接分支；解码40+11个名称指针/NUL字符串及四项bridge跳表，增加2个helper窗口；产物 arrival_field_query_methods.json。并行新增actor专项和selector修复保留。新CI待回读；不修改生产机器人，runtime_verified=false、production_eligible=false。

## 第十一阶段：51项原版参数恢复与 PlayerCheckAI 语义纠正

[Run 46455528424](https://github.com/969981/ACNH_Resources/actions/runs/46455528424) success，artifact 15396886128 2555144 bytes，实际下载及独立复算 SHA256 4566f2ab143176aafd8979ed34c52d351783277f70d809ecc6d04c3cda99dac7 一致，21 JSON；FieldSystem root引用候选2026、selector上下文32/32、PlayerActor 14窗口、行为名称直接注册调用候选329。后者不是329种独立行为，也不是输入权限的证明。
[Run 46455657678](https://github.com/969981/ACNH_Resources/actions/runs/46455657678) success，artifact 15396617223 2605100 bytes，实际下载复算 SHA256 e88c7b7d52c8075e0245635e875478a043388ae583530d00577fb18fbdff9b49 一致，22 JSON，arrival_field_query_methods.json 读取3方法、40/40 Stage、11/11 AI，bridge原始4字节 00 0B 04 08。

Stage参数表索引0..39：cTalkingNpcHouse,cTalkingPlayerHouse,cTalkingPlayerEntranceRoom,cOtherPlayerHouse,cField,cAnyNpcHouse,cIdrTanukichi,cVisitPHouse,cVisitNPCHouse,cMuseumFish,cMuseumInsect,cMuseumFossil,cTailor,cMametubu,cMysteryTourIsland,cIdrOffice,cTitle,cPhotoStudioIsland,cCheckStageSymbol00,cCheckStageSymbol01,cMuseumArt,cPhotoStudio,cWherearenOffice,cWherearenNpcGarden,cIdrDream,cWherearenNpcRoom0,cWherearenNpcRoom1,cWherearenOffice1,cWherearenMainIsland,cWherearenEditFacility,cWherearenFacilityEntrance,cMuseumCafe,cKappeiIsland,cCloudIsland,cCloudIslandIndoor,cCloudIslandAll,cHotelRoom,cEditHotelRoom,cHotelEntrance,cCloudIslandTalkingPlayerHouse。原始 EFD100 BR，40项u16表RVA406A474、基址EFD104。末尾 EFE3A8 返回1、EFE3B0返回0；还存在EFE3D4..EFE408跳回主体的分支，不能以首个RET作为完整函数边界。参数索引不是实际场景编号。

PlayerCheckAI 参数0..10：cGetDemo_PickupFullItem,cGetDemo_ScoopFullItem,cGetDemo_InsectFullItem,cGetDemo_FishFullItem,cGetDemo_DiveFishFullItem,cGetDemo_DiveFishCreatureFullItem,cGetDemo_DiveFishPlantsFullItem,cGetDemo_DiveFishPearlFullItem,cPickupFlower_FullItem,cPickupVegetable_FullItem,cPickupFtr_FullItem。全部是FullItem相关行为而非通用ControlReady。EA1564调用24581E0，然后按11项u8表406A2F4、基址EA158C跳转；普通相等分支 CSET NE，另有特殊范围检查，精确参数映射待新CI。NULL上下文返回0、索引>7返回1，不能视0为通用成功。

实际读取 [025581e0.c](../derived/3.0.3/ghidra12.2/c/81/025581e0.c) blob 0e266a3b402dc196537ef284728b65301063f372；与原始窗口首部一致。先检查玩家索引/OnlineMachine有效参与记录，再从玩家句柄表VA054F5738所指对象+DE8+4*index读取u32句柄，GOT VA04BB27C0 对应的Actor管理器，按句柄高位选择记录并验证Actor+248 bit1未置位、+230完整句柄相等、线程/状态门禁和类型虚谓词；成功读取Actor+1D98（0x3B3*8）的u32，否则返回0xC。Actor+150低32位等于1是其中一项门禁，不可独立当作可操作。GOT目标及全helper原始窗口待新CI；没有确认本机玩家索引Getter，不能把0固定为本机。

BridgeSlope 四项分派：case0→EFCC10（A）、case1→EFCC3C（B）、case2→EFCC20（A且B）、case3→EFCC30（A或B），满足条件时返回0，否则1。A/B分别读取 [02b61020.c](../derived/3.0.3/ghidra12.2/c/10/02b61020.c) blob f82c6fef196ddcf13ded4ea4cc9b2a24c0542c70 和 [02b61630.c](../derived/3.0.3/ghidra12.2/c/16/02b61630.c) blob 3093e2b00e92f3f4bd1b77439ea2afac974e8b84；原始指令对账，两者参数0均读取FieldSystem+1F8槽，经场景+148附属接口、+8取得结构目录，枚举时调用1260490，并分别安装不同回调描述符 RVA49A4B50/49A4BC8。实际读取 [01360490.c](../derived/3.0.3/ghidra12.2/c/04/01360490.c) blob 64c8a5edaf72a6f451247a585e847726a08bb235，取得结构记录、解析资源映射及坐标/类型；不证明唯一岛屿身份。两个helper可在场景为空时选静态备用接口，外部观察不可将无结构解释为未抵达。具体A/B桥/坡对应仍需回调体证实。

新增 [d8d3410](https://github.com/969981/ACNH_Resources/commit/d8d341061008120242a79c463aaaf3a11c025a30)：认证40项Stage u16跳表和11项AI u8跳表，扩展Actor lookup及结构记录辅助窗口、GOT重定位，输出 arrival_query_dispatch.json。仅静态证据、不调用或写入游戏、不记录玩家身份值。CI待回读，runtime_verified=false、production_eligible=false。

## 第十二阶段：玩家行为注册与更新门禁

[Run 46457302682](https://github.com/969981/ACNH_Resources/actions/runs/46457302682) success，artifact 15397307055 2722185 bytes，本地实际 zipfile/json 解包26份JSON并复算 SHA256 ac086a0c533e0503ebdf1421e11a43abb684a2b098315cf2996ae465171417e9，与GitHub digest一致。arrival_query_dispatch.json 的40项Stage及11项AI跳表均已导出。ActorManager GOT 4AB27C0→4B93E08；PlayerHandleOwner 4AB4718→53F5738；index context 4AB39B0→4BD19D8；default index 4AB32E0→538E140；session 4AB27D0→527D558；fallback index 4AB5038→538E168。arrival_player_update_handle.json 实际8个callback byte control、6 GOT、13窗口。Field/Backend线性root provenance扫描结果0 loads/0 stores，不能证明槽位没有读写者。

Wait 228FA18→226AF00、Move 2290770→2318A58、DemoWait 2291854 均以 Actor+17CF bit0、Actor+60→+1138附属对象的AE/B4组合为更新门禁，随后取Actor+70→+280行为编号，超过148(hex)或空对象时按0处理。Wait/Move调用业务函数后比较前后编号，相同则递增Actor+1C04；DemoWait短路径也可递增该字段，因此不是输入许可。Wait业务226B144、Move业务2318C80/2318F44、转向候选231AA6C调用3DBB160，部分路径的state machine receiver是Actor+70对象+278。不能调用这些有副作用的更新方法来检测到达。

实际逐项回读329个注册调用上下文，328处通过mov w1 immediate/wzr解析编号；唯一间接常量0x228ED10 mov w1,w20，原始0x2287278 mov w20,#0x140，寄存器跨调用按AAPCS64保留；这组编号覆盖0..328。每组调用前在栈上形成名称描述符，原始指令中常见三组STP reg,xzr写入局部描述符+10/+20/+30，仍需独立证明回调角色与接收者。新增 [de5131f](https://github.com/969981/ACNH_Resources/commit/de5131f599921c812849d7c9e6283e45a7accd0e)，局部寄存器追踪、名称原始字节验证、编号覆盖断言及三个callback store候选，输出arrival_player_behavior_registry.json；新CI 46459309552待验收，未提前声明名称或回调覆盖数量。

从实际stage跳表窗口再核对参数4 cField→EFD264、14 cMysteryTourIsland→EFD8B4、32 cKappeiIsland→EFDBBC，分别加载位编号3/0x11/0x1F后汇合EFDC6C；33 cCloudIsland→EFDBD8，构造hash DB5D97B8后转EFDD8C。这证明Query参数索引不等于实际场景类别标志。目标岛身份仍须独立验证。当前研究为静态、只读，不修改正式机器人，runtime_verified=false, production_eligible=false。

## 第十三阶段：329项注册表完整验收及行为回调归属纠正

[Run 46459309552](https://github.com/969981/ACNH_Resources/actions/runs/46459309552) failure，但已上传可审计部分产物15398140995；实际下载3076758 bytes，复算SHA256 4fea0a683cc922504f4d6d3dd6e0479b5609af6ba305a9a95fd8c38ec6b6a115 一致。真实日志记录329项、329不同名称、328个三回调候选，随后发生TypeError unsupported operand type(s) for /: 'int' and 'str'。并行修复后的 [Run 46459882881](https://github.com/969981/ACNH_Resources/actions/runs/46459882881) success，artifact 15397404632 实际下载3138497 bytes、本地复算SHA256 8ae0a773d506cb0f3ee2de2d682fc00ea47d9a7c93a0d3a3b645e08a224392e5 一致，30 JSON；再解析arrival_player_behavior_registry.json，329个唯一编号/名称、328组三回调记录。state0 State::cHide 在2287054..2287094明确只注册名称和编号，未出现其他状态的三个显式STP描述符写入；不据此断言运行时无回调。selected数组此前空是名称过滤未包含State::c前缀，不是原版无这些状态。

|ID|原版名称|+20回调RVA|
|---:|---|---|
|2|State::cWaitNoController|228F3A8|
|5|State::cWait|228F894|
|6|State::cWaitAfterWarp|228FA18|
|12|State::cMove|22905BC|
|13|State::cTurn|2290770|
|14|State::cRemoteMove|2290928|
|21|State::cDemoWait|2291684|
|22|State::cDemoMove|2291854|
|23|State::cDemoTurn|22919CC|
|25|State::cMenuWait|2291D80|
|66|State::cSubHostSceneChangeWait|2296368|
|67|State::cSubHostWaitMainHostDoorOutEnd|229651C|
|238|State::cLanding|22A9DFC|

纠正第十二阶段临时名称：原先标作Wait/Move/DemoWait的三个更新入口实际是cWaitAfterWarp/cTurn/cDemoMove；其共同门禁只能视为行为更新条件，不能认作输入许可。完整329名称中没有Airport、Airplane、Flight、Fly、Arrive、Depart、Visitor子串；cLanding的名称不能单独证明机场降落，cNetWait/cNetSwing/cNetGetDemo/cNetRelease也不能仅凭Net子串解释为网络流程。需以具体回调和EventFlow执行链为准。

实际CI日志还记录6个handle根、4条边、16窗口；CurrentField局部路径扫描1193个seed、890个load候选、0 store、1个seed预算截断，正向对照通过。零store不证明无发布者。新增 [a7bcfd7](https://github.com/969981/ACNH_Resources/commit/a7bcfd77d6b99503050264a5537fc1b4a66ce923)：根据注册表修正三个旧窗口标签、selected名称筛选，新增14项关键状态和39个显式回调描述符的有界指令窗口、注册helper窗口及名称/编号/+20槽位断言，输出arrival_behavior_role_audit.json。CI尚待回读。仅静态分析，未修改生产机器人、未进行实机观察，runtime_verified=false、production_eligible=false。

## 第十四阶段：抵达判定阶段性结论与行为回调复核

[Run 46460571113](https://github.com/969981/ACNH_Resources/actions/runs/46460571113) success，head a7bcfd77d6b99503050264a5537fc1b4a66ce923；artifact 15398092805 实际下载3168577 bytes，容器独立计算SHA256 b8f10c82ba612452cc769f089fa3cedc5012c928e70394b8697a2b5fd0500b24 一致，31 JSON。实际读取arrival_behavior_role_audit.json、arrival_player_behavior_registry.json及arrival_join_completion.json：14个关键状态、39个显式回调窗口；329名称/编号、328组三描述符。以认证原始注册表为准，纠正其他文档中按邻接回调推定的名称。

JoinGame正常完成原始指令再次确认：1C454D4清session+3C8；1C454D8清+3D8；1C45544 MOV W8,#1；1C45548 ADD X0,X19,#378；1C4554C STRB W8,[X19,#AB1]；1C45550 MOV W8,#10；1C45558 LDR W1,[X29,#1C]；1C4555C BL 3DBB160。异常poll=2从1C454C8设置26走状态切换。故同一主动跨岛事务观察0F→10为网络加入完成的首选证据；AB1=1、3C8清零为该正常路径辅助证据，AB1生命周期未闭合、空表也可能发生在错误清理路径，不独立判成功。OnlineOwner root RVA527D558指针槽→owner+10 session→session+380当前状态。要求版本匹配、对象有效与一致采样，拒绝用错误、回滚、断线、未知值或旧会话满足条件。网络完成不保证目标岛身份或控制权。

新增实读行为回调：
- cWait(5) +20=228F894，函数至228F908 RET；只检查更新门禁、状态值并在符合条件时递增+1C04。无直接输入许可检查。
- cWaitNoController(2) +20=228F3A8，至228F4AC RET；在更新门禁允许、Actor+178==0、BehaviorObject+288==0x7A(cDoorIn注册编号，字段语义尚未确认)时调用15E026C并写附属对象+2EC/+2E5；未见直接向cWait切换。
- cWaitAfterWarp(6) +20=228FA18，228FA70调用226AF00；实际读取 [0236af00.c](../derived/3.0.3/ghidra12.2/c/af/0236af00.c) blob bf4b7aad136b825f82c9ca9eb90f9d0b7acd9d1d：Actor+178非零时返回，包含摇杆向量长度、阈值、玩家身份检查及向状态12(cMove)转换路径，另有状态2及246(cSwimWait)相关分支。不是纯输入谓词。
- cMove(12) +20=22905BC，2290614调用2341368；实际读取 [02441368.c](../derived/3.0.3/ghidra12.2/c/13/02441368.c) blob f1261abd50ce83904fb66873df33e46d2d7dcf8b：包含原版字符串PlayerSharePlayWarpSceneIn、+17D4掩码、+1C04计数阈值及场景/行为请求。名称cMove不能直接等价于已获得自由移动权限。
- cDemoWait(21) +20=2291684，22916DC调用22BA778；实际读取 [023ba778.c](../derived/3.0.3/ghidra12.2/c/a7/023ba778.c) blob 42db0b83579ba1c1d5e9a77e3160f6ed1ae1c4c3，涉及角度/位置插值及组件虚调用，非只读查询。
以上仅为有界原始指令与已读C导出交叉核对；不调用这些函数，不修改游戏或机器人。

阶段性判定分层：NetworkJoined=本次访问事务内观察cJoinGame→cVisitor；TargetFieldVerified=独立确认实际加载地图属于目标岛（未闭合）；ControlReady=有效SelfActor、正确活动地图及已证实的输入许可/演出完成谓词（未闭合）。AutosaveCoordinator+10==9及+43C bit3清除只作普通访客保存空闲的辅助证据，不当作输入锁。IsMyVillage的原版玩家与保存身份比较也不独立证明活动地图；不得把MainField类别、Mode3存在、cWait或cMove单独视为目标岛或控制权。当前可进入只读实机观测阶段，记录自有设备正常操作中的状态时序与已知目标岛，对照加入成功/取消/断线/其他访客进入/存档/过场等负例。未实际执行真机测试，runtime_verified=false，production_eligible=false。
