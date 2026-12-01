---
title: ACNH 3.0.3 原版联机状态机与状态名称指针
version: 1.0
updated: 2026-12-01
status: static-partial
runtime_verified: false
production_eligible: false
tags: [ACNH, Native, Online, StateMachine, Pointer, Arrival]
---

# ACNH 3.0.3 原版联机状态机与状态名称指针

关联笔记：[[跨岛飞行与远方岛屿抵达判定]] · [[16-Online状态机与UI组件根交叉验证]] · [[01-ELF地址空间与证据等级]] · [[ACNH303_MODE3_ARRIVAL_NATIVE_EVIDENCE_20261130]]

## 1. 结论与证据范围

联机主状态机包含 47 个原版注册编号（0x00～0x2E），每个状态拥有独立名称描述符和回调记录。正常加入流程从 cJoinGame（0x0F）转到 cVisitor（0x10）。保存协调器是独立状态机，包含 31 项（0x00～0x1E），不能混用其状态编号。本文区分运行时字段地址、动态数组指针、静态字符串 RVA、函数 RVA。

原版 Build ID：`ff1d1c05670db6021c85b624a710b96300000000000000000000000000000000`。NSO SHA256：`68c7fbeda353f8e4a283eac6a9b99e713e72a327048214bf6a4e7214616b87c1`；ELF SHA256：`145903c25d37a7c90e8818440bcf462b3dca490e11e45cf435605ab00d709664`。仅适用于该版本和映像；未进行实机读取或运行时验收。

## 2. 地址空间与指针表示

- `M`：运行时 Main 模块基址（随进程变化）。
- `P(a)`：从有效地址 a 读取 little-endian 64 位指针；`U32(a)`、`U8(a)`：读取相应宽度的无符号整数。
- Main RVA = Ghidra VA - 0x100000。运行时地址 = M + RVA；不要把 Ghidra VA 直接当作运行时地址，也不要将 RVA 当作 Heap 偏移。
- 对象地址需校验有效性；NULL、读失败、越界、版本错误或前后对象变化均应视为 Unknown。状态 0 是合法的 cInvalid；初始化值 0xFFFFFFFF 是独立哨兵，不等同于 cInvalid。

## 3. 联机主状态运行时指针链

```text
M + 0x0527D558   (OnlineOwner 指针槽, u64)
  └─ P(...) = O
     ├─ P(O + 0x00) = OnlineMachine（独立对象）
     └─ P(O + 0x10) = S（Session，0xAC0 字节）
         └─ SM = S + 0x378（内嵌状态机，不解引用）
            └─ U32(SM + 0x08) = U32(S + 0x380) = CurrentState
```

GOT RVA 0x04AB27D0 通过原版重定位指向 0x0527D558。运行时应直接从全局槽取对象指针，而不是误把 GOT 槽或代码地址当状态值。Owner 发布路径 Main+0x1CBC638 将 Session 指针写入 Owner+0x10。构造函数 Main+0x1C41828 初始化状态机；Main+0x3DBB160 负责状态切换。

## 4. 联机 StateMachine 布局

| StateMachine 偏移 | Session 偏移 | 类型 | 证据 / 语义 |
|---|---|---|---|
| +0x00 | +0x378 | ptr64 | 状态机类型地址点 |
| +0x08 | +0x380 | u32 | 当前状态编号 |
| +0x0C | +0x384 | u32 | 当前状态计数，切换清零；单位未确认 |
| +0x10 | +0x388 | u32 | 上一状态编号 |
| +0x14 | +0x38C | u32 | 上一状态计数 |
| +0x18 | +0x390 | u32 | 初始状态编号（未进入时使用） |
| +0x1C | +0x394 | u32 | 注册配置的状态数量 |
| +0x21 | +0x399 | u8 | 切换路径置 1 的标志，完整语义待证 |
| +0x28 | +0x3A0 | u32 | 回调记录容量 |
| +0x30 | +0x3A8 | ptr64 | 回调记录数组 R，动态分配 |
| +0x38 | +0x3B0 | u32 | 名称描述符容量 |
| +0x40 | +0x3B8 | ptr64 | 名称描述符数组 N，动态分配 |

原版分配函数 Main+0x3DBAC90：回调记录 stride=0x40，47×0x40=0xBC0；名称描述符 stride=0x10，47×0x10+8=0x2F8（含前置数量头），保存的数组指针跳过 8 字节头。

## 5. 原版名称指针如何计算

名称记录地址公式（所有 47 项适用）：

```text
N = P(S + 0x3B8)
nameCount = U32(S + 0x3B0)
nameDescriptor = N + state * 0x10
namePointerSlot = nameDescriptor + 0x08
```

仅当 state < nameCount、N 有效且版本匹配时才有意义。初始化 C 显示每项前 8 字节为字符串描述符类型地址点，后 8 字节为字符串数据指针；原版注册函数 Main+0x3DBAF40 解析 `State::cXXX`，按最后一个 `::` 截取后缀，并经描述符虚函数 +0x10 赋值。因此 `P(namePointerSlot)` 是当前最有依据的运行时短名称读取候选。**尚未独立核对该虚函数实现和真机数据，不能宣称实际指针内容已验收。**

例如 cVisitor 的状态号是 0x10，记录偏移为 0x100，候选字符串指针槽是 N+0x108；cJoinGame 是 N+0xF8。`N` 不是固定 Main RVA，它由游戏动态分配，不能记录一次地址长期使用。

| 状态 | 值 | 名称记录偏移 | 候选字符串指针槽偏移 |
|---|---|---|---|
| cHost | 0x07 | N+0x70 | N+0x78 |
| cJoinGame | 0x0F | N+0xF0 | N+0xF8 |
| cVisitor | 0x10 | N+0x100 | N+0x108 |
| cHostAcceptNewVisitor | 0x13 | N+0x130 | N+0x138 |
| cVisitorAcceptNewVisitor | 0x15 | N+0x150 | N+0x158 |
| cVisitorLeave | 0x18 | N+0x180 | N+0x188 |
| cRollbackVisitor | 0x24 | N+0x240 | N+0x248 |
| cSelfError | 0x25 | N+0x250 | N+0x258 |
| cError | 0x26 | N+0x260 | N+0x268 |

### 静态名称字符串与动态名称指针的区别

静态字符串是编译进原版 Main 的 `State::cXXX` NUL 结尾字节序列。若其 RVA 是 r，则全文字符串地址为 M+r；短名称 `cXXX` 的字节起始地址为 M+r+7。动态描述符可能保存该后缀指针，也可能通过虚函数采用其他存储方式，需以 setter 和实际读取验证，不把两者武断等同。

## 6. 全部 47 个原版联机状态

地址均为 Main RVA，静态字符串列是 `State::` 前缀起始地址。前 29 项由本地实际 CI 原始构造窗口的 ADRP/ADD、STP 参数及注册 BL 顺序与 C 注册表交叉核对；尚未独立逐个复读字符串原始字节，故等级为“地址形成证据”。后 18 项当前窗口不覆盖，明确留空。所有 47 项名称及三回调地址来自原版 C 注册函数；没有把邻接回调归给其他状态。Slot1/2/3 对应记录 +0x10/+0x20/+0x30，不强行将全部命名为 enter/update/exit。

| 状态值 | 原版短名称 | 名称指针槽相对 N | 全名字符串 RVA | 注册调用 RVA | Slot1 RVA | Slot2 RVA | Slot3 RVA |
|---|---|---|---|---|---|---|---|
| 0x00 | cInvalid | +0x008 | 0x03FE4CA6 | 0x01C41E20 | 0x01C4379C | 0x01C437A0 | 0x01C437A4 |
| 0x01 | cStartup | +0x018 | 0x03FFF2F6 | 0x01C41E70 | 0x01C437AC | 0x01C437EC | 0x01C4396C |
| 0x02 | cCleanup | +0x028 | 0x03F67DFF | 0x01C41EC8 | 0x01C43970 | 0x01C43A3C | 0x01C43B7C |
| 0x03 | cReady | +0x038 | 0x03FC05CF | 0x01C41F20 | 0x01C43B80 | 0x01C43D10 | 0x01C43DA4 |
| 0x04 | cSearchSession | +0x048 | 0x03F5CEB1 | 0x01C41F80 | 0x01C43DE8 | 0x01C43E28 | 0x01C43F6C |
| 0x05 | cBeginHost | +0x058 | 0x03FE4D51 | 0x01C41FDC | 0x01C43F70 | 0x01C440A4 | 0x01C44224 |
| 0x06 | cEndHost | +0x068 | 0x03F87678 | 0x01C4203C | 0x01C44228 | 0x01C4426C | 0x01C443B0 |
| 0x07 | cHost | +0x078 | 0x03F7772F | 0x01C4209C | 0x01C443B4 | 0x01C443D4 | 0x01C445C8 |
| 0x08 | cCloseSession | +0x088 | 0x03FA6869 | 0x01C420F8 | 0x01C445CC | 0x01C44614 | 0x01C44758 |
| 0x09 | cOpenSession | +0x098 | 0x03F7C9E5 | 0x01C42150 | 0x01C44764 | 0x01C447A8 | 0x01C448EC |
| 0x0A | cConnect | +0x0A8 | 0x03FC9C6E | 0x01C421AC | 0x01C448F8 | 0x01C4493C | 0x01C44ABC |
| 0x0B | cDisconnect | +0x0B8 | 0x03FEF8E3 | 0x01C42208 | 0x01C44AE0 | 0x01C44B20 | 0x01C44C64 |
| 0x0C | cWaitEntry | +0x0C8 | 0x03FDA61D | 0x01C42264 | 0x01C44C68 | 0x01C44C6C | 0x01C44D28 |
| 0x0D | cEntry | +0x0D8 | 0x03F920E4 | 0x01C422C0 | 0x01C44D2C | 0x01C44D4C | 0x01C44FE4 |
| 0x0E | cCancelEntry | +0x0E8 | 0x03F5CEC7 | 0x01C4231C | 0x01C44FE8 | 0x01C450FC | 0x01C45244 |
| 0x0F | cJoinGame | +0x0F8 | 0x03FF4EB0 | 0x01C42378 | 0x01C45248 | 0x01C453F4 | 0x01C455C4 |
| 0x10 | cVisitor | +0x108 | 0x03F6D2CA | 0x01C423D4 | 0x01C455E0 | 0x01C455EC | 0x01C45808 |
| 0x11 | cHostCheckAcceptVisitor | +0x118 | 0x03FEA06D | 0x01C4242C | 0x01C4580C | 0x01C45860 | 0x01C45A58 |
| 0x12 | cHostCancelAcceptVisitor | +0x128 | 0x03FD5237 | 0x01C42488 | 0x01C45A60 | 0x01C45AA0 | 0x01C45C04 |
| 0x13 | cHostAcceptNewVisitor | +0x138 | 0x03FBB68F | 0x01C424E4 | 0x01C45C10 | 0x01C45EB0 | 0x01C467D0 |
| 0x14 | cVisitorSetupAcceptVisitor | +0x148 | 0x03FFF306 | 0x01C42540 | 0x01C467E8 | 0x01C46838 | 0x01C469A8 |
| 0x15 | cVisitorAcceptNewVisitor | +0x158 | 0x03F72507 | 0x01C4259C | 0x01C469AC | 0x01C46A40 | 0x01C46BB0 |
| 0x16 | cVisitorRequestLeave | +0x168 | 0x03F87688 | 0x01C425F8 | 0x01C46BC8 | 0x01C46C10 | 0x01C47008 |
| 0x17 | cVisitorCancelLeave | +0x178 | 0x03FEA08C | 0x01C42654 | 0x01C4700C | 0x01C47128 | 0x01C4749C |
| 0x18 | cVisitorLeave | +0x188 | 0x03FBB6AC | 0x01C426B0 | 0x01C474A0 | 0x01C4752C | 0x01C4769C |
| 0x19 | cHostCheckLeaveVisitor | +0x198 | 0x03FCA640 | 0x01C4270C | 0x01C476B4 | 0x01C476F4 | 0x01C47864 |
| 0x1A | cHostCancelLeaveVisitor | +0x1A8 | 0x03FB601D | 0x01C42768 | 0x01C4786C | 0x01C478C0 | 0x01C47A04 |
| 0x1B | cHostSeeOffLeaveVisitor | +0x1B8 | 0x03FE4D63 | 0x01C427C4 | 0x01C47A08 | 0x01C47AD4 | 0x01C47C6C |
| 0x1C | cStayVisitorSetupSeeOffVisitor | +0x1C8 | 0x03F9C2EA | 0x01C42820 | 0x01C47D38 | 0x01C47D60 | 0x01C47EF8 |
| 0x1D | cVisitorSeeOffLeaveVisitor | +0x1D8 | 待验证 | 待验证 | 0x01C47EFC | 0x01C47F90 | 0x01C48100 |
| 0x1E | cHostRequestPurge | +0x1E8 | 待验证 | 待验证 | 0x01C48118 | 0x01C4815C | 0x01C483F0 |
| 0x1F | cHostCancelPurge | +0x1F8 | 待验证 | 待验证 | 0x01C483F8 | 0x01C48444 | 0x01C4859C |
| 0x20 | cHostPurgeSession | +0x208 | 待验证 | 待验证 | 0x01C485A0 | 0x01C487C0 | 0x01C48930 |
| 0x21 | cVisitorSetupPurge | +0x218 | 待验证 | 待验证 | 0x01C48940 | 0x01C48968 | 0x01C48B7C |
| 0x22 | cVisitorPurgeSession | +0x228 | 待验证 | 待验证 | 0x01C48B80 | 0x01C48C3C | 0x01C48DB0 |
| 0x23 | cRollbackHost | +0x238 | 待验证 | 待验证 | 0x01C48DC0 | 0x01C48E40 | 0x01C49298 |
| 0x24 | cRollbackVisitor | +0x248 | 待验证 | 待验证 | 0x01C492B0 | 0x01C49350 | 0x01C4983C |
| 0x25 | cSelfError | +0x258 | 待验证 | 待验证 | 0x01C49854 | 0x01C4997C | 0x01C49AC4 |
| 0x26 | cError | +0x268 | 待验证 | 待验证 | 0x01C49B80 | 0x01C49C2C | 0x01C49D74 |
| 0x27 | cVisitorRequestGymnastics | +0x278 | 待验证 | 待验证 | 0x01C49D7C | 0x01C49E4C | 0x01C49FF0 |
| 0x28 | cVisitorCancelGymnastics | +0x288 | 待验证 | 待验证 | 0x01C49FF8 | 0x01C4A10C | 0x01C4A288 |
| 0x29 | cVisitorSetupGymnastics | +0x298 | 待验证 | 待验证 | 0x01C4A28C | 0x01C4A2B4 | 0x01C4A424 |
| 0x2A | cVisitorRadioGymnastics | +0x2A8 | 待验证 | 待验证 | 0x01C4A428 | 0x01C4A45C | 0x01C4A5A4 |
| 0x2B | cHostCheckGymnastics | +0x2B8 | 待验证 | 待验证 | 0x01C4A5A8 | 0x01C4A6C0 | 0x01C4A844 |
| 0x2C | cHostCancelGymnastics | +0x2C8 | 待验证 | 待验证 | 0x01C4A85C | 0x01C4A8B0 | 0x01C4AA10 |
| 0x2D | cHostRadioGymnastics | +0x2D8 | 待验证 | 待验证 | 0x01C4AA14 | 0x01C4AA34 | 0x01C4AB7C |
| 0x2E | cHostReturnFromCloudIsland | +0x2E8 | 待验证 | 待验证 | 0x01C4AB80 | 0x01C4AC98 | 0x01C4AE08 |

## 7. 原版回调表地址

`R=P(S+0x3A8)`，容量 `U32(S+0x3A0)`。第 i 条回调记录为 `R+i*0x40`。

| 记录偏移 | 内容 |
|---|---|
| +0x00 | 类型地址点（Ghidra VA 0x04A59B98 / Main RVA 0x04959B98） |
| +0x08 | Receiver，注册时为 Session |
| +0x10/+0x18 | Slot1 成员函数指针描述符两字 |
| +0x20/+0x28 | Slot2 成员函数指针描述符两字 |
| +0x30/+0x38 | Slot3 成员函数指针描述符两字 |

原版 C 中这 47 项成员指针第二字均为 0。此表与名称表不同，也与 +0x3C8 的子流程表不同。回调地址用于静态研究和定位；回调具有副作用，不应作为外部检测接口调用。

## 8. 子流程与抵达相关字段

| Session 偏移 | 类型 | 语义 |
|---|---|---|
| +0x3C0 | ptr64 | 子流程回调 Receiver，构造时指向自身 |
| +0x3C8 | ptr64 | 当前 FlowRecord 表（stride 0x20） |
| +0x3D0 | u32 | 子等待状态（不是主状态） |
| +0x3D4 | u32 | 当前子流程步骤数量 |
| +0x3D8 | i32 | 当前步骤索引 |
| +0x3DC/+0x3DE | u16/u16 | 调度计数候选，单位未确认 |
| +0xAA0 | u32 | 分支选择字段，等于 3 时使用备用流程；完整枚举待证 |
| +0xAB1 | u8 | JoinGame 正常完成路径置 1，清除生命周期未闭合 |

普通 JoinGame 子表 Main+0x49559C8（22 步）；备用 Main+0x4955C88（17 步）。普通路径第 15 个零基索引进入 State4 等待，随后还有六步；备用路径没有这对 Set4/Poll4。因此不得把 `cArriveVisitor`、子等待状态清零、空子表或 JoinMarker 单独当作抵达成功。

原版 JoinGame 更新回调 Main+0x1C453F4；正常末步后 0x1C454D4/0x1C454D8 清表和索引，0x1C4554C 写 AB1=1，0x1C4555C 调用状态切换函数，进入 cVisitor。错误路径可转 cError（0x26）。状态切换函数原版 C 中先处理旧记录，再写 SM+8，清 SM+C，保存旧状态/计数至 +10/+14，设置 +21，并触发新状态的记录虚函数。不得直接写状态或调用这些有副作用的函数。

## 9. 独立自动保存 / 联机保存协调器

```text
A = P(M + 0x0546AA70)
SaveSM = A + 0x08
SaveState = U32(A + 0x10)
SaveCallbackCount = U32(A + 0x30)
SaveCallbackTable = P(A + 0x38)
SaveNameCount = U32(A + 0x40)
SaveNameTable = P(A + 0x48)
SaveNameDescriptor = SaveNameTable + SaveState*0x10
SaveNamePointerSlot = SaveNameDescriptor + 8（与联机名称表同类候选）
```

GOT RVA 0x04AB27F0，分配大小 0x5E8。构造函数 Main+0x25BD9A0。当前状态是独立的 31 项枚举，不是 Session+0x380 的别名。普通访客保存空闲 cVisitorIdle=0x09；共享保存协调掩码 A+0x43C 的 Bit3 不能解释为输入锁。NULL 或未知状态不是 ready。

### 全部 31 个保存状态名称地址

来自已下载原版专项 `arrival_autosave_coordinator.json` 的名称地址形成记录，配合原版 C 注册顺序；地址为全名 `State::...` 的 Main RVA。

| 值 | 原版短名称 | 名称字符串 RVA | 名称指针槽相对 SaveNameTable | 地址形成指令 RVA |
|---|---|---|---|---|
| 0x00 | cIdle | 0x03FE3B76 | +0x008 | 0x025BDC58 |
| 0x01 | cWaitSaveIconOpen | 0x03F7302B | +0x018 | 0x025BDC9C |
| 0x02 | cAutoSave | 0x03FF5A93 | +0x028 | 0x025BDCF8 |
| 0x03 | cHostIdle | 0x03FA1D44 | +0x038 | 0x025BDD48 |
| 0x04 | cHostSetupDecision | 0x03FB1B1B | +0x048 | 0x025BDD9C |
| 0x05 | cHostWaitDecision | 0x03F8D955 | +0x058 | 0x025BDDF4 |
| 0x06 | cHostWaitSaveIconOpen | 0x03FCB255 | +0x068 | 0x025BDE48 |
| 0x07 | cHostAutoSave | 0x03F9D10F | +0x078 | 0x025BDE9C |
| 0x08 | cHostWaitOthersSave | 0x03FCB272 | +0x088 | 0x025BDEF0 |
| 0x09 | cVisitorIdle | 0x03F7D39A | +0x098 | 0x025BDF40 |
| 0x0A | cVisitorSetupDecision | 0x03FA1D55 | +0x0A8 | 0x025BDF94 |
| 0x0B | cVisitorWaitSaveOrder | 0x03FE0418 | +0x0B8 | 0x025BDFDC |
| 0x0C | cVisitorWaitSaveIconOpen | 0x03F7D3AE | +0x0C8 | 0x025BE044 |
| 0x0D | cVisitorAutoSave | 0x03FF045F | +0x0D8 | 0x025BE098 |
| 0x0E | cVisitorWaitSaveResult | 0x03FAC5BC | +0x0E8 | 0x025BE0EC |
| 0x0F | cCommit | 0x03FD5D62 | +0x0F8 | 0x025BE140 |
| 0x10 | cRollback | 0x03FBB6F0 | +0x108 | 0x025BE194 |
| 0x11 | cWherearenIslandsIdle | 0x03FF0477 | +0x118 | 0x025BE1E4 |
| 0x12 | cWherearenIslandsPrepareSave | 0x03FD5D71 | +0x128 | 0x025BE22C |
| 0x13 | cWherearenIslandsWaitSaveIconOpen | 0x03F88294 | +0x138 | 0x025BE288 |
| 0x14 | cWherearenIslandsAutoSave | 0x03F882BD | +0x148 | 0x025BE2E4 |
| 0x15 | cCloudIslandIdle | 0x03FD5D95 | +0x158 | 0x025BE340 |
| 0x16 | cCloudIslandWaitSaveIconOpen | 0x03FB6C00 | +0x168 | 0x025BE39C |
| 0x17 | cCloudIslandAutoSave | 0x03FE59E9 | +0x178 | 0x025BE3F8 |
| 0x18 | cCloudIslandHostIdle | 0x03FB6C24 | +0x188 | 0x025BE454 |
| 0x19 | cCloudIslandHostSetupDecision | 0x03FE0435 | +0x198 | 0x025BE4B0 |
| 0x1A | cCloudIslandHostWaitDecision | 0x03FF5AA4 | +0x1A8 | 0x025BE50C |
| 0x1B | cCloudIslandHostWaitSaveIconOpen | 0x03F8D96E | +0x1B8 | 0x025BE568 |
| 0x1C | cCloudIslandHostAutoSave | 0x03F9D124 | +0x1C8 | 0x025BE5C4 |
| 0x1D | cCloudIslandVisitorIdle | 0x03FC60DD | +0x1D8 | 0x025BE620 |
| 0x1E | cCloudIslandVisitorSetupDecision | 0x03FE5A05 | +0x1E8 | 0x025BE67C |

## 10. 如何用这些证据理解抵达

原版网络加入完成的首选证据是同一有效访问事务中观察 cJoinGame(0x0F) → cVisitor(0x10)。保存空闲 cVisitorIdle(0x09) 只表示保存子系统的状态。原版名称是便于日志和诊断的标签；整数状态仍是主判据。已访问其他岛不等于当前岛就是预期目标，更不等于玩家已可操作。当前地图身份、SelfActor/输入控制权和正常抵达/取消/断线/第三方加入等真机对照尚未完成。本笔记仅作为原版结构与只读诊断研究，不将候选字段接入正式自动派送。

## 11. 证据与复现

- [原版 Session 构造函数 C（01d41828）](https://github.com/969981/ACNH_Resources/blob/3.0.3_Unpack/derived/3.0.3/ghidra12.2/c/18/01d41828.c) — blob `042eaad9d045be6ce7073873dc8d61fb0fde9f44`。
- [原版 StateMachine 分配函数 C（03ebac90）](https://github.com/969981/ACNH_Resources/blob/3.0.3_Unpack/derived/3.0.3/ghidra12.2/c/ac/03ebac90.c) — blob `f71525d67eb75aa9f62e4429f8b2301967cc8788`。
- [原版名称注册函数 C（03ebaf40）](https://github.com/969981/ACNH_Resources/blob/3.0.3_Unpack/derived/3.0.3/ghidra12.2/c/af/03ebaf40.c) — blob `ffe6bffdabb049e5efb473898b5b17d342dc6cdf`。
- [原版状态切换函数 C（03ebb160）](https://github.com/969981/ACNH_Resources/blob/3.0.3_Unpack/derived/3.0.3/ghidra12.2/c/b1/03ebb160.c) — blob `ec3b9e269c410a0194b572c3fc3e666073990839`。
- [原版保存协调器构造函数 C（026bd9a0）](https://github.com/969981/ACNH_Resources/blob/3.0.3_Unpack/derived/3.0.3/ghidra12.2/c/d9/026bd9a0.c) — blob `1d3db43ba3477f88bf1edf2d6fc630d657534a9c`。
- [已通过 CI 46460571113](https://github.com/969981/ACNH_Resources/actions/runs/46460571113)，[Artifact 15398092805](https://github.com/969981/ACNH_Resources/actions/runs/46460571113/artifacts/15398092805)，本地复算 SHA256 `b8f10c82ba612452cc769f089fa3cedc5012c928e70394b8697a2b5fd0500b24`。已实际解包 `arrival_callback_tables.json` / `arrival_autosave_coordinator.json`。
- [本轮新增专项扫描提交 6911871](https://github.com/969981/ACNH_Resources/commit/691187179a54df3d4cefe29cf4f60b70a403db5a)，目标输出 `arrival_online_state_names.json`，补齐 47 项 NUL 字节和名称 setter 虚表目标；尚未用完成的专项产物验证，不能提前声明 47/47 字符串 RVA 已恢复。

## 12. 仍待验证

1. 余下 18 项联机名称的静态 RVA、全部 47 项 NUL 原始字节与注册指令的独立专项验收。
2. 名称描述符虚表 +0x10 setter 实际实现及运行时字符串指针内容；检查是否直接指向静态字符串后缀。
3. 实机上对象生命周期、状态机快照一致性、目标岛唯一身份和真实输入权限。

研究状态：`runtime_verified=false`，`production_eligible=false`。

### 本轮新 CI 状态补记

[Run 46543605457](https://github.com/969981/ACNH_Resources/actions/runs/46543605457) 已完成，整体失败。日志显示 `ValueError: unexpected descriptors before first registration`，未打印 `ARRIVAL_ONLINE_STATE_NAMES`。因此新名称专项尚未得到可验收结果；本文件仍以此前成功产物及原版 C 为证据，不把新扫描器提交当成通过验收。
