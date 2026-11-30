# ACNH Item Metadata Readable V1

原版 3.0.3 与 NHSE 的资源独立保存，不把 NHSE 枚举编号当作原版 kind ID。

## 文件索引

| 输入 | 可读产物 | 编码/含义 |
|---|---|---|
| ItemKind.bcsv | [原始 CSV](../../UnPack/1/Bcsv/ItemKind.csv)、[字段实名 CSV](ItemKind.named.csv) | 189 行，保留未恢复的 hash 字段 |
| ItemParam.bcsv | [完整原始 CSV](../../UnPack/1/Bcsv/ItemParam.csv)、[列布局 JSON](../../UnPack/1/Bcsv/ItemParam.json) | 既有完整表，JSON 是元数据而非行数据；另见 ItemCapabilityCore |
| item_kind.bin | [CSV](item_kind.csv) | u8，数组下标为 Item ID，枚举是 NHSE ItemKind |
| item_size.bin | [CSV](item_size.csv) | u8，NHSE ItemSizeType，尺寸单位为游戏整格；未知尺寸留空 |
| item_menuicon.bin | [CSV](item_menuicon.csv) | little-endian u16，NHSE ItemMenuIconType |
| item_sort_order.bin | [CSV](item_sort_order.csv) | u8，服饰分组排序值，不是全局排名 |
| ItemStack.txt (NHSE dumper 输出名) | [原版值](ItemStack.native.csv)、[NHSE 运行时表](ItemStack.nhse.csv) | 原版有符号 s16；NHSE dumper 将 0 转为 1、-1 转为 10，并跳过部分服饰/None；运行时字典单独提取 |

NHSE 的四个数组各有 14,987 个槽位，**不代表有 14,987 个真实道具**。空洞由零填充，零本身也可能为有效枚举值；应与原版 ItemParam ID 集合交叉校验。NHSE 的原始枚举/二进制版本与 3.0.3 原版不保证相同。

## 原版字段字典

字段哈希为 CRC32(`字段名 u8`)；已核对 189 行的值均为 0 或 1。以下中文为静态字段语义说明，非运行时许可保证。

| 原版字段 | CRC32 | 中文含义 |
|---|---|---|
| `CanPut` | `0x5D389FBF` | 能否投放到地面 |
| `CanSetItem` | `0x49129B27` | 能否作为背包道具 |
| `CanFtr` | `0x90BC0855` | 家具布置资格 |
| `CanBury` | `0x472724ED` | 埋入地下资格 |
| `CanPlant` | `0xD4697FF8` | 种植资格 |
| `CanEat` | `0x9B433DD5` | 食用资格 |
| `CanSell` | `0x3D4F3F42` | 出售资格 |
| `CanSellSimple` | `0xB52FE52E` | 简易出售相关资格 |
| `CanGift` | `0x06012035` | 礼物相关资格 |
| `CanSetChest` | `0xDAE27694` | 仓库存放资格 |
| `CanSetCloset` | `0x1BCD4858` | 衣柜相关资格 |
| `CanSetInTrashBox` | `0xC8A5A762` | 回收箱相关资格 |
| `CanPutWallAndFloor` | `0xD223F25C` | 墙面及地板布置相关资格 |
| `CanNpcPresent` | `0x0732BB98` | NPC赠礼相关资格 |
| `CanNpcBirthdayPresent` | `0x2C1B3B5B` | NPC生日赠礼相关资格 |
| `CanUsePhotoStudio` | `0x5218C48C` | 摄影工作室相关资格 |
| `CantTakeOver` | `0xC37A683C` | 继承或携带限制标记，运行时语义未证实 |
| `IsCollectAchievement` | `0xFD3B7C9A` | 收集成就相关标记，运行时语义未证实 |

- `CanPut` 不是访客拾取判定；需独立验证 FieldItem、玩家权限和联机状态。
- `CanSetItem` 不是全部运行时背包合法性判定。
- `CantTakeOver` 不直接等价于不能带回自己岛屿。
- `MultiHoldMaxNum` 原始有符号值不得被 NHSE 的标准化值覆盖；特殊数量、金额或字段物品仍需专门逻辑。
- `ItemSizeType` 的普通尺寸、墙饰、地毯应分别解释；NHSE 的运行时未知尺寸回退 1×1 并不证明真实尺寸。

## 源码和复现

- [NHSE GameBCSVDumper.cs](https://github.com/kwsch/NHSE/blob/master/NHSE.Parsing/GameBCSVDumper.cs)；[ItemInfo.cs](https://github.com/kwsch/NHSE/blob/master/NHSE.Core/Structures/Item/ItemInfo.cs)。精确 Git blob SHA 见 [manifest.json](manifest.json)。
- 原版 CSV / BCSV 字节核验及原版类别关联：[ItemCapabilityCore](../../Scripts/acnh303_item_capability_core.py)。
- 可读导出转换器：`python Scripts/acnh_item_metadata_readable.py --root . --nhse /path/to/NHSE --out Research/ItemMetadataReadable`（脚本默认不修改原始 BCSV）。
- 完整 ItemParam 原始 CSV 已在仓库，不复制 9.56 MB 文件。转换器另提供可选实名列导出，保留所有未知字段。
