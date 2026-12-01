# ItemResourceCore V2.0 — 原版基因转换表消费者
[[ITEM_RESOURCE_CORE_V19]] · [[ITEM_RESOURCE_CORE_V18]] · [[ITEM_RESOURCE_CORE_V16]]

V1.9 实际 CI 46548726696 success，artifact 15440810342，ZIP SHA256 5988f90a199c9b8304f18408e46e0ace5bd86466decd8f429b24d9cbad32abc8。原版 04102EF8 decode=[0,1,1,2]，041749E0 encode=[0,1,3]；256输入/81规范字节/6561有序双亲条件概率模型通过。10与01均为杂合，子代规范输出01。未闭合BCSV列顺序、记录存储偏移、随机数逐状态重放。01240CD0唯一已识别直接BL点01218680；不含间接调用。工具17处半字候选（6 STRH/11 LDRH），连续三指令加1候选0。

V2.0复核固定V1.9产物和原版NSO/ELF text哈希。全量扫描两个基因转换表的ADR与有界ADRP+ADD，停止于基址寄存器被覆盖或控制流边；记录地址形成和局部内存消费者，非完整数据流。保存01218680前后各256B调用区间、两组四字段hash位域指令摘要；回读17处工具半字候选并检查非紧邻同寄存器加1、同基址写回及比较。所有候选均未证明基址对象类型。输出gene_consumer_evidence.json及manifest，CI日志打印紧凑原生地址。未改游戏、未将候选值用于SDK写入。Studio数据库实体待迁移；CI提交时未验收。
