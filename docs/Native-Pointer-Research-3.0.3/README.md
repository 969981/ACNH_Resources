---
title: ACNH 3.0.3 Native 指针研究
tags: [ACNH, ELF, AArch64, Ghidra, Native, Pointer]
version: 3.0.3
updated: 2026-11-24
---

# ACNH 3.0.3 Native 指针研究 · MOC

本目录根据本轮原始研究合订版拆分；[原始合订版](../28-ACNH-3.0.3-Native-Pointer-Research.md)保留历史原文。本目录为研究与技术资料，不是已经通过实机验收的地址库。

## 研究与技术文档

1. [[01-ELF地址空间与证据等级]] · [GitHub 阅读](01-ELF地址空间与证据等级.md)
2. [[02-全局根槽与Native对象]] · [GitHub 阅读](02-全局根槽与Native对象.md)
3. [[03-Main逐行反汇编与伪代码]] · [GitHub 阅读](03-Main逐行反汇编与伪代码.md)
4. [[04-Heap到Main根指针与存档结构]] · [GitHub 阅读](04-Heap到Main根指针与存档结构.md)
5. [[05-R100重定位与后续验收]] · [GitHub 阅读](05-R100重定位与后续验收.md)
6. [[06-完整根槽引用逐行索引]] · [GitHub 阅读](06-完整根槽引用逐行索引.md)

7. [[07-保存管理器与玩家村民动态根]] · [GitHub 阅读](07-保存管理器与玩家村民动态根.md)

8. [[08-保存管理器生命周期与Friendship静态验收]] · [GitHub 阅读](08-保存管理器生命周期与Friendship静态验收.md)

9. [[09-保存后端析构与玩家Payload]] · [GitHub 阅读](09-保存后端析构与玩家Payload.md)
10. [[10-跨岛派送指针与Native交付链]] · [GitHub 阅读](10-跨岛派送指针与Native交付链.md)
11. [[11-跨岛派送与赠礼ELF函数导航]] · [GitHub 阅读](11-跨岛派送与赠礼ELF函数导航.md)
12. [[12-R109赠礼实例判定与字段消费者]] · [GitHub 阅读](12-R109赠礼实例判定与字段消费者.md)
13. [[13-Heap动态根与中文语言偏移对账]] · [GitHub 阅读](13-Heap动态根与中文语言偏移对账.md)
14. [[14-Language与Time原生根恢复]] · [GitHub 阅读](14-Language与Time原生根恢复.md)

13. [[13-跨岛派送背包扣减与道具环证据]] · [GitHub 阅读](13-跨岛派送背包扣减与道具环证据.md)

14. [[14-旅馆交易与DIY材料消费排除审计]] · [GitHub 阅读](14-旅馆交易与DIY材料消费排除审计.md)

15. [[15-PocketMenu与PutUnitIcon原生状态机]] · [GitHub 阅读](15-PocketMenu与PutUnitIcon原生状态机.md)

16. [[16-PutUnitIcon原始指令与SelectCursor验收]] · [GitHub 阅读](16-PutUnitIcon原始指令与SelectCursor验收.md)

16. [[16-Online状态机与UI组件根交叉验证]] · [GitHub 阅读](16-Online状态机与UI组件根交叉验证.md)

17. [[17-UI根重定位与消息窗口生命周期]] · [GitHub 阅读](17-UI根重定位与消息窗口生命周期.md)

17. [[17-UI全局根与PutUnitIcon重定位审计]] · [GitHub 阅读](17-UI全局根与PutUnitIcon重定位审计.md)

18. [[18-对话序列与光标页面虚表专项]] · [GitHub 阅读](18-对话序列与光标页面虚表专项.md)

18. [[18-背包扣减调用者与UI生命周期原始证据]] · [GitHub 阅读](18-背包扣减调用者与UI生命周期原始证据.md)

19. [[19-共享选择结果对象与扣减回调重定位]] · [GitHub 阅读](19-共享选择结果对象与扣减回调重定位.md)

19. [[19-差异虚函数原始指令与语言矩阵验收]] · [GitHub 阅读](19-差异虚函数原始指令与语言矩阵验收.md)

20. [[20-背包查找删除语义与EventFlow工厂审计]] · [GitHub 阅读](20-背包查找删除语义与EventFlow工厂审计.md)

20. [[20-七组跳转表与背包索引证据]] · [GitHub 阅读](20-七组跳转表与背包索引证据.md)

21. [[21-EventFlow构造链与选择结果生产者验收]] · [GitHub 阅读](21-EventFlow构造链与选择结果生产者验收.md)

21. [[21-PocketMenu专用页面回调与共享状态机]] · [GitHub 阅读](21-PocketMenu专用页面回调与共享状态机.md)

22. [[22-PocketMenu二十状态与事件消费链]] · [GitHub 阅读](22-PocketMenu二十状态与事件消费链.md)

22. [[22-EventFlow名称对账与PocketMenu命令分发]] · [GitHub 阅读](22-EventFlow名称对账与PocketMenu命令分发.md)

23. [[23-PocketMenu外层状态请求与事件生命周期]] · [GitHub 阅读](23-PocketMenu外层状态请求与事件生命周期.md)

23. [[23-PocketMenu命令映射与PutUnitIcon入口]] · [GitHub 阅读](23-PocketMenu命令映射与PutUnitIcon入口.md)

24. [[24-菜单命令对象与PutUnitIcon结果事务边界]] · [GitHub 阅读](24-菜单命令对象与PutUnitIcon结果事务边界.md)

24. [[24-双请求槽优先级与UI组件遍历]] · [GitHub 阅读](24-双请求槽优先级与UI组件遍历.md)

25. [[25-菜单描述符与命令实际赋值]] · [GitHub 阅读](25-菜单描述符与命令实际赋值.md)

25. [[25-组件更新许可与对话状态注册]] · [GitHub 阅读](25-组件更新许可与对话状态注册.md)

26. [[26-对话原生状态与关闭谓词]] · [GitHub 阅读](26-对话原生状态与关闭谓词.md)

26. [[26-菜单资源根发布与普通物品分发]] · [GitHub 阅读](26-菜单资源根发布与普通物品分发.md)

27. [[27-对话关闭请求与父窗口消费者]] · [GitHub 阅读](27-对话关闭请求与父窗口消费者.md)

27. [[27-菜单名称索引与资源目录构建]] · [GitHub 阅读](27-菜单名称索引与资源目录构建.md)

28. [[28-父窗口空闲谓词与UI调度顺序]] · [GitHub 阅读](28-父窗口空闲谓词与UI调度顺序.md)

28. [[28-菜单名称指针表与Native编号]] · [GitHub 阅读](28-菜单名称指针表与Native编号.md)

29. [[29-父窗口子序列协调与选项状态]] · [GitHub 阅读](29-父窗口子序列协调与选项状态.md)

29. [[29-PutUnitIcon物品资格与放置结果边界]] · [GitHub 阅读](29-PutUnitIcon物品资格与放置结果边界.md)

30. [[30-放置请求记录与业务结果虚表]] · [GitHub 阅读](30-放置请求记录与业务结果虚表.md)

30. [[30-对话管理器Main根与十状态业务机]] · [GitHub 阅读](30-对话管理器Main根与十状态业务机.md)

31. [[31-放置业务六状态与关联对象绑定]] · [GitHub 阅读](31-放置业务六状态与关联对象绑定.md)

31. [[31-选项结果记录与对话事务清理]] · [GitHub 阅读](31-选项结果记录与对话事务清理.md)

32. [[32-业务初始化描述符与Host状态]] · [GitHub 阅读](32-业务初始化描述符与Host状态.md)

32. [[32-选择态请求生产者与反向选项索引]] · [GitHub 阅读](32-选择态请求生产者与反向选项索引.md)

33. [[33-业务初始化闭合与分发偏移]] · [GitHub 阅读](33-业务初始化闭合与分发偏移.md)

34. [[34-消息业务分发与物品网格生产者]] · [GitHub 阅读](34-消息业务分发与物品网格生产者.md)

33. [[33-选项标识来源与MSBT文本处理]] · [GitHub 阅读](33-选项标识来源与MSBT文本处理.md)

34. [[34-选项属性分发与Ready消息续接]] · [GitHub 阅读](34-选项属性分发与Ready消息续接.md)

35. [[35-FieldSystem与原生物品网格数据所有权]] · [GitHub 阅读](35-FieldSystem与原生物品网格数据所有权.md)

35. [[35-原版MSBT属性审计与特殊NPC资源]] · [GitHub 阅读](35-原版MSBT属性审计与特殊NPC资源.md)

36. [[36-FieldSystem生命周期与ItemLayer工作缓冲区]] · [GitHub 阅读](36-FieldSystem生命周期与ItemLayer工作缓冲区.md)

37. [[37-ItemLayer接口绑定与工作快照验收]] · [GitHub 阅读](37-ItemLayer接口绑定与工作快照验收.md)

36. [[36-机场EventFlow消息关联与显式退出]] · [GitHub 阅读](36-机场EventFlow消息关联与显式退出.md)

38. [[38-ItemLayer接口返回对象与构造调用者]] · [GitHub 阅读](38-ItemLayer接口返回对象与构造调用者.md)

37. [[37-EventFlow动作工厂与消息业务桥接]] · [GitHub 阅读](37-EventFlow动作工厂与消息业务桥接.md)

39. [[39-ItemLayer接口复制与第三类对象工厂]] · [GitHub 阅读](39-ItemLayer接口复制与第三类对象工厂.md)

40. [[40-ItemLayer变体工厂与构造标志闭合]] · [GitHub 阅读](40-ItemLayer变体工厂与构造标志闭合.md)

38. [[38-原版Query别名与消息动作完成条件]] · [GitHub 阅读](38-原版Query别名与消息动作完成条件.md)

## 联机状态机专题

- [[ACNH303_原版联机状态机与状态名称指针]] · [GitHub 阅读](ACNH303_原版联机状态机与状态名称指针.md) — 47 项联机状态、141 个回调、31 项保存状态及原版名称指针。

## 上游证据及可复现工具

- [外部工具指针原始审计](../26-External-Tool-Pointer-ELF-Audit.md)
- [ELF 审计执行结果](../27-External-Pointer-ELF-Audit-Results.md)
- [候选地址数据库](../../derived/3.0.3/external_pointers/candidates.json)
- [ELF 审计脚本](../../Scripts/acnh303_external_pointer_audit.py)
- [R100 重定位索引脚本](../../Scripts/acnh303_r100_relocation_index.py)
- [R100 保存根与生命周期结构化证据](../../derived/3.0.3/external_pointers/save_root_r100_evidence.json)
- [R100 实际 SQLite 构建产物](https://github.com/969981/ACNH_Resources/actions/runs/45308001227/artifacts/14881442847)
- [ELF 审计 CI 45313390861](https://github.com/969981/ACNH_Resources/actions/runs/45313390861)
- [Build ID 指针数据库 JSON](../../derived/3.0.3/external_pointers/build_id_pointer_index.json)
- [保存后端 ELF CI](https://github.com/969981/ACNH_Resources/actions/runs/45320066579)
- [离线快照比对工具](../../Scripts/acnh303_save_snapshot_compare.py)
- [Ghidra 导出进度](../../derived/3.0.3/ghidra12.2/progress.json)

原始合订版提到的独立 ZIP、Evidence/external-pointer-audit.json、trace_native.py、heap_to_main.py、NativeRootTrace.java 未在本次同步中取得原文件，故仅保留其来源、设计和命令说明；不宣称已提交或重新执行。已有仓库脚本与上述本地附带脚本是不同交付物。

## 当前研究台账

|优先级|任务|证据状态|下一步验收|
|---|---|---|---|
|P0|0x526C708 初始化|注册与状态机逻辑已恢复|核对相邻槽及回调语义|
|P0|0x526C708 清理|两处清零指令|确定函数边界与调用者|
|P0|0x59E6A60 构造|四类子对象分配|补全子对象类型与生命周期|
|P0|0x59E6A60 注销|清零指令已定位|核对析构路径|
|P0|玩家坐标|已恢复消费者|逐跳确认五级链及 XYZ|
|P0|R100 关联|真实 SQLite 通过完整性检查；确认保存根及其他 6 条 RELR|扩展 ELF 指令引用与后端虚表定位|
|P0|GSavePlayer 根|双后端 getter 原始指令及背包、铃钱、里数、仓库描述符已恢复|真实载荷、持久化偏移与固定 Heap 对照|
|P0|GSaveNpc 根|共享全局根 RELR 已确认；B+0xa8 描述符到十条 NPC 原生载荷已恢复|实机载荷及保存文件对照|
|P0|保存管理器根|RVA 0x5474040 BSS 已确认；注册/初始化/条件注销及主体首虚函数目标已恢复|两种 +0x38 与主体析构入口原字已核对；继续真实快照验收|
|P0|Friendship +0x46|原始字段索引 10 + Native 0x3c = 0x46 静态确认|实际载荷与存档值对照|
|P1|游戏时间|时间计算逻辑已恢复|时间对象根与生命周期|
|P1|碰撞相关对象|状态选择逻辑已恢复|调用链与对象布局|
|P1|12 条原字不匹配 Main 地址|原始指令已对账|真实 3.0.2 ELF 双版本匹配|
|P1|聊天对象|118 条读取候选|缓冲区字段和长度|
|P1|生物生成率|待研究|参数加载器与原生消费者|
|P1|3.0.2 → 3.0.3|缺双版本 ELF 证据|身份校验、CFG 与语义对照|
|P2|Build ID 指针数据库|已生成 Build ID JSON 注册表和 SQLite 构建工具|真实快照与版本迁移复验|

## 验收规则

- 静态证据、运行时证据、工具历史声明分别记录。
- ELF 文件身份、RVA、Ghidra VA、运行时绝对地址和 heap 相对地址不可混用。
- 未确定的函数边界、根槽、每跳偏移或 Build ID 不填入已验证字段。
- 以授权离线只读分析为边界；历史写入地址默认禁用。
