# ItemResourceCore V2.4 — 默认花卉基因与背包关联
[[ITEM_RESOURCE_CORE_V23]] · [[ITEM_RESOURCE_CORE_V22]] · [[ITEM_RESOURCE_CORE_V19]]

V2.3 CI 46551561445 success，artifact 15441158562。24/24种子，08D23365=1与次级ID有效完全一致。原版01241050明确按主要植物ID匹配遗传行，并检查08D23365非零后读取四列编码返回；标志为优先默认基因选择的语义，原版名称未确认。没有flag时保存最后匹配行候选，不能忽略后续6AC5A6DF路径及资源状态。012418E0执行stage0/1后继、2原样、3回退的一步转换；不是无条件归一到stage2。0124C150排除60284/5/6及物种0x2B，再对0x23..0x2B范围花卉调用默认基因函数，将byte存对象+0xC（包装内record+4）。不是存档持久化证明。

直接核对FgMainParam+20字段6AC5A6DF的24个非空值，V2.4通过原始ItemParam ID连接检验名称、资源名称和kind hash，保留记录哈希；不声称已证明完整种植动作。52个主要植物ID生成默认基因选择候选，其中24有flag优先，28最后匹配候选。V2.3数据库副本新增seed_inventory_link及flower_default_gene_candidate。复核原版NSO/ELF及三份Ghidra blob，输出金玫瑰两个繁殖区间常量周围指令，另记录默认基因初始化调用点。CI提交时尚未验收，浇水、金玫瑰生成条件、工具耐久、Studio实体迁移仍未完成。