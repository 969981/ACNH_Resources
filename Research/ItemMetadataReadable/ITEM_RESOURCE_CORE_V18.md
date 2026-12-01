# ItemResourceCore V1.8 — 花卉加载器方法与 PlayReport 排查
[[ITEM_RESOURCE_CORE_V17]] · [[ITEM_RESOURCE_CORE_V16]] · [[ITEM_RESOURCE_CORE_V14]]

V1.7 CI 46547123446 成功，artifact 15439680296。固定 ZIP SHA256 与原版 NSO/ELF text SHA。追踪 FgFlowerHeredity getter 012479F4 的 04988808 槽以及 FgMainParam getter 01243D64 的 04988000/04988058 槽：逐个原版重定位方法候选，控制流有界遍历，记录分支、直接调用、间接跳转、未探索边；第二层按距已知 hash 位点的距离优先，最多128个调用目标。跨无条件分支可能进入其他函数，因此不能把访问集合冒充函数边界或加载器身份。另按0x400间隔聚合35处字段 hash 候选，并保存实际原始指令窗口。

UseCount 025DAB0C 字符串的 025DAB30 BL 真实目标为02605B30（Capstone RVA+0x100000）。已回读该 Ghidra C 文件 blob 8a9b1bb9a0204d2fb4f01f1cb64fff3dbf521f3e：下层读取报告对象+8，在对象+38 bit0门控下更新+44计数，调用 nn::prepo::PlayReport::Add。该引用是统计报告参数路径，不是已证实道具耐久度 Getter/Setter，不将报告计数解释为工具耐久度。未证明 UseCount 的具体事件名称。新增原版 BL 目标硬断言及反编译 blob 校验。

产物 flower_method_traces.json/manifest.json。无实机或游戏写入。原生基因位域、浇水状态、耐久度、Studio 实体入库待后续；CI 提交时待验收。
