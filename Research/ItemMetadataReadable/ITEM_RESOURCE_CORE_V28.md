# ItemResourceCore V2.8 — 繁殖概率与地图位图
[[ITEM_RESOURCE_CORE_V27]] · [[ITEM_RESOURCE_CORE_V26]] · [[ITEM_RESOURCE_CORE_V25]]

V2.7 CI 46554525549 success, artifact 15442227204, 262144 mask vectors. 0124F928唯一直接调用022C2960；0124F8BC唯一直接调用022ADD78。012303AC实际读写对象+20并经链表/虚调用，不能与花卉包装+0C的金玫瑰setter合并。直接BL计数不排除间接调用。

012168D8 score返回保存w21；01216A14乘数100，01216A1C UMULL，01216A20高32位，01216A24 CMP w21,w12，01216A28 B.LS跳过后续路径。因此条件通过roll<score。均匀uint32精确命中数ceil(min(score,100)*2^32/100)，与百分比近似差小于1/2^32。不是全日繁殖概率。012168B0..C4与01216908..1C提取bit10..12且<=4才递增bit8..12，即原始c0..19增1，20..31保持。并不将超20非法值强制归零。

0122ADE0原版blob a0492f83b8e495e176509d87e0591c528d59b164：mode1读DAT_0514DA88的144x128 bitmap，mode0读动态bitmap（root+1C24C8及+1C24D0两值相加），其他mode返回0。坐标先除2向零截断，允许-1映射0。byte=(x+y*144)>>3，bit=x&7。0124D150使用返回bit0赋值花卉FreeParam bit23，生产者及业务含义未确认。V2.8记录两个直接caller原始窗口及状态位候选。新增704条件概率行、32计数转换行，226边界、8192计数及18432坐标位映射验证。CI提交时待验收。磁盘存档、实机、工具耐久度、Studio实体迁移未完成。