# ItemResourceCore V3.1 — 核心工具资源与耐久度专项
[[ITEM_RESOURCE_CORE_V30]] · [[ITEM_RESOURCE_CORE_V20]] · [[ITEM_RESOURCE_CORE_V16]]

V3.0 CI 46558743606 success, artifact 15445365266. 实际离线验收 gene256/roundtrip32768/preservation196608/slot327680/coordinate18432/lookup2048/score704，合计578496。022C22F4直接BL 26处，坐标位图setter7、clear1、getter4。26个花卉动作调用分布在022C13A0..022C1A00，传递同一动作对象及局部相邻坐标，不能因此确认各水壶类型。

原版ItemKind.bcsv blob 0541661b1409455962c73c9cc7e2ea4f13d709fd（189行、30列、152B），英文标签87BF00E8、UniqueID54706054。Axe row27 ID14、Net row25 ID15、FishingRod row24 ID16、Shovel row26 ID17、Slingshot row29 ID18、Watering row28 ID19。row index 与资源UniqueID不同。ItemAct.bcsv blob bc59ebec02ddaaa5f2bdefbb9d5b8df19f366d85（82行、9列、120B）。V3.1原始ItemParam按英文类别CRC联合六类工具及ItemAct，保留ID、原名、资源名、action hash、原行SHA。工具最大耐久、UseCount语义不按名字推断。
前序V1.6 01AE4D10为工具类别条件参数getter，返回包装+0C，不能等同耐久度。此前UseCount字符串属于PlayReport路径。V3.1扩大至完整NSO/ELF原版text扫描 unsigned immediate LDRH +6/+14，24指令范围内同一未变更基址、跟踪MOV及ADD/SUB #1等传播，再匹配STRH。只为候选，不是穷尽全部耐久指令或证明对象类型，不能把一般半字写回当作工具耐久。保留工具getter和花卉动作直接调用。CI待验收。Studio、实机、工具损坏逻辑仍未完成。