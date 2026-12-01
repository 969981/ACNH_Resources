---
title: ACNH 原版图片、BCSV、多语言资源维护与版本升级手册
tags: [ACNH, RomFS, BCSV, MSBT, BNTX, resource-maintenance]
baseline: 3.0.3
---

# 原版资源维护与版本升级手册

统一入口：从用户合法持有的游戏解包后的 RomFS 开始，保留原版数据、可复现解析、来源证据和部署产物四层。不把第三方 CDN、模型重绘或近似别名当作原版图标。不上传密钥。新增版本使用独立目录/分支，避免覆盖旧版本。

## 1. 原始资源与输出路径（3.0.3 已核对）

原始 RomFS 根目录 `e10617820db06889e1638499478da0de_NCA/1/`（以下 ROM 均相对此目录）。解包镜像 `UnPack/1/`。路径区分大小写。

| ROM 路径/模式 | 用途 | 当前输出/证据 |
|---|---|---|
| Model/Layout_FtrIcon_*.Nin_NX_NVN.zs | 道具、家具、变体图标 | assets/images/items-rom/；assets/images/items/（混合来源，查证据）；assets/evidence/rom-items/ |
| Model/Layout_ClosetIcon_*.Nin_NX_NVN.zs | 衣柜服装图标 | assets/images/clothing-original-layout/ClosetIcon/ |
| Model/Layout_GardeningIcon_*.Nin_NX_NVN.zs | 园艺图标 | assets/images/completion-original-layout/；以 R73 溯源索引定位具体文件 |
| Model/Layout_NpcIcon_*.Nin_NX_NVN.zs | NPC 头像 | assets/images/villager/icons/ |
| Model/Layout_NpcBromide_*.Nin_NX_NVN.zs | 村民照片 | assets/images/villager/photos/ |
| Model/Layout_FtrIcon_PosterNpc*.Nin_NX_NVN.zs | 海报道具 | assets/images/villager/posters/ |
| Model/Layout_FtrIcon_BromideNpc*_Remake_0_0.Nin_NX_NVN.zs | 照片道具基础款 | assets/images/villager/bromide-items/ |
| Bcsv/*.bcsv | 原始静态参数 | UnPack/1/Bcsv/*.csv、*.json |
| Message/String_*.sarc.zs | 道具、NPC、服装组等名称 | UnPack/1/Message/；assets/evidence/rom-database/ |
| Message/{Dialog,LayoutMsg,Mail,System,TalkFtr,TalkNNpc,TalkObj,TalkSNpc,TalkSys,Tutorials}_*.sarc.zs | 对话、界面、邮件、系统文本等 | 独立解包；不可算入 String 专项覆盖 |
| Message/App.msbp | 消息项目资源 | 原始文件；独立研究 |

图片历史验收：FtrIcon 25794、GardeningIcon 383、ClosetIcon 5480、NpcIcon 488，共 32145 个源；另一个村民图片统计为头像 488、照片 481、海报 486、照片基础款 479，共 1934，和前四家族有重叠。不是 1934 名村民。PNG 解码成功并不代表 Native UI 合成等价。

参考：[四家族](ACNH303_R69_R73_ALL_FOUR_ORIGINAL_ICON_FAMILIES.md)、[道具提取](ACNH303_ROM_ITEM_ICON_EXTRACTION.md)、[村民提取](ACNH303_ROM_VILLAGER_PHOTO_EXTRACTION.md)。精确文件级映射查 `assets/evidence/rom-completeness/r73-four-family-original-image-completeness.json`、`assets/evidence/rom-villager/reconciliation.json` 及各批次 JSON，而不是根据同名图片猜测。

## 2. BCSV 数据字典

每个表的源路径是 ROM/Bcsv/<表名>.bcsv；对应解包 CSV/JSON 在 UnPack/1/Bcsv/。下列文件名已核对存在；具体字段业务语义仍须查对应证据。

| 表名 | 用途 |
|---|---|
| ItemParam | 道具主表；唯一 ID、资源名、细分类及 107 个原版字段 |
| ItemKind | 类别、静态规则和堆叠候选 |
| ItemRemake、ItemRemakeCommonPattern、ItemRemakeCommonPatternCategory | 改造参数和通用图案；默认组合需独立证明 |
| ItemClothGroup、ItemColor、ItemOutfitInfo、ItemOutfitCategory、ItemOutfitHangerInfo | 服装组、颜色、穿戴相关数据 |
| ItemSize、ItemShareTexture、ItemMenuIcon、ItemUnitIcon | 尺寸、共享纹理、菜单及单位图标关联候选 |
| ItemFilter、ItemStrSort、ItemUIFurnitureCategory、ItemUIContextMenu | 筛选、排序、家具分类、菜单相关参数 |
| RecipeCraftParam | DIY 配方，原始 ID、材料字段需核对语义 |
| NmlNpcParam、SpNpcParam | 普通村民、特殊 NPC |
| NmlNpcRaceParam、NpcLooksParam、NpcLife、NpcInterest | 种族、外观、生活及兴趣参数 |

3.0.3 历史基线：ItemParam 11178 行、107 字段、548 bytes/row；ItemKind 189；RecipeCraftParam 924；普通村民 417、特殊 NPC 74。ItemParam SHA256 9f31230158ab9ace881fe6e5c64579e206f5318646d8d77d8ac7c197abed3609。ItemParam.hash_54706054 为唯一 ID、hash_3FEBC642 为 ResName、hash_FC275E86 为原始细类；NmlNpcParam.hash_48EF0398 为 ResName；ItemKind.hash_87BF00E8 为 Label。未知字段保留原 hash、类型、宽度、偏移和原始字节，不自行填义。

解析器： [acnh_formats.py](../Scripts/acnh_formats.py) 的 parse_bcsv；[unpack_acnh.py](../Scripts/unpack_acnh.py)；[R84 原始字段导出](ACNH303_R84_ITEMPARAM_107_FIELDS_SOURCE_AND_EXPORT.md)。注意 unpack_acnh.py 当前默认输出目录拼写 Unpack，仓库实际目录 UnPack，显式指定输出。

## 3. 多语言原始包

14 个地区 locale：CNzh、TWzh、JPja、KRko、USen、EUen、USes、EUes、USfr、EUfr、EUde、EUit、EUnl、EUru。各地区独立保存；不是 14 种不同语言。Zstandard → SARC → MSBT（LBL1/TXT2 等）→ label + text_raw + text_plain + 控制码证据。
- Item/STR_ItemName_31_Fish.msbt / Fish_00328：道具 ID 标签示例。
- Npc/STR_NNpcName.msbt / ant00：村民名称示例。
- Outfit/GroupName/STR_OutfitGroupName_Tops.msbt / 018：服装组名称示例。
- 普通物品以数字 ID 及成员/label 关联；服装组候选与精确 ID 分开；NPC 用原版 ResName/键，不以翻译名作主键。
- 3.0.3 String 历史验收：1862 个 MSBT，408156 条文本；156492 个 item×locale 中 75712 直接 ID、72296 服装组候选、8484 缺失。普通村民 5838/5838 名称强关联；特殊 NPC 名称不冒充已验证。控制码保留原始内容与异常记录。

参考 [多语言数据库](ACNH303_R76_R81_NATIVE_MULTILINGUAL_ITEM_DATABASE.md)、[网页导出](23-Web-14Locale-Item-Villager-Export.md)。

## 4. 现有工具与执行入口

安装 Python 3.11+、`python -m pip install -r Scripts/requirements.txt -r Scripts/requirements-media.txt`，图片转换使用现有 workflow 所固定并校验 SHA256 的 nintoolbox/wimgt。记录 Python、依赖、工具二进制 SHA 和源 commit；不要直接信任任意最新工具。

| 阶段 | 仓库脚本（Scripts/） | CI（.github/workflows/） |
|---|---|---|
| BCSV / SARC / MSBT 基础解码 | acnh_formats.py, unpack_acnh.py | acnh303-incremental-unpack.yml |
| 原版道具 BNTX→PNG | acnh303_rom_item_icons.py, acnh303_babybed_texture_export.py | acnh303-rom-item-icons.yml |
| 村民图片 | acnh303_villager_rom_extract.py, acnh303_villager_rom_verify.py | acnh303-villager-rom-extract.yml |
| 图标家族完整性 | acnh303_r69_native_layout_incremental.py, acnh303_r71_verify_all_closets.py, acnh303_r73_verify_image_family_closure.py | acnh303-r71-all-closet-icons.yml, acnh303-r73-final-source-closure.yml |
| 语言包与原始文本 | acnh303_r75_original_message_npc_audit.py, acnh303_r76_msbt_probe.py | acnh303-r76-msbt-full-probe.yml |
| 原版道具/NPC SQLite | acnh303_r77_build_native_catalog.py | acnh303-r77-native-item-villager-sqlite.yml |
| 服装组关联 | acnh303_r79_outfit_group_probe.py, acnh303_r80_clothing_group_enrich.py | acnh303-r80-native-clothing-group-join.yml |
| 数据库独立验证 | acnh303_r81_validate_database.py | acnh303-r81-sqlite-integrity.yml |
| 村民来源/原始字段 | acnh303_r82_villager_original_sources.py, acnh303_r84_native_item_database.py | acnh303-r82-villager-original-sources.yml, acnh303-r84-native-item-database.yml |
| 网页 JSON/SQLite 分片 | acnh303_web14_export.py | acnh303-web14-full-export.yml |

3.0.3 本地小样例（在仓库根目录运行；先在临时工作树执行，避免改动已提交证据）：

```sh
python Scripts/unpack_acnh.py --root . --out UnPack --file Bcsv/ItemParam.bcsv --dry-run
python Scripts/unpack_acnh.py --root . --out UnPack --file Bcsv/ItemParam.bcsv
python Scripts/acnh303_rom_item_icons.py plan --root . --plan-file icon-plan.json --sparse-patterns icon-sparse.txt
python Scripts/acnh303_rom_item_icons.py export --root . --plan-file icon-plan.json --wimgt /path/to/wimgt --pilot
python Scripts/acnh303_villager_rom_extract.py --root . --wimgt /path/to/wimgt --pilot 3
python Scripts/acnh303_web14_export.py --root . --include-msbt-archive --out artifacts/acnh303-web14
```

图标流程：.zs → 解压 → FRES/BNTX → BRTI → wimgt DECODE → PNG；单纹理且 BRTI 名吻合才标成品，否则隔离。每次记录源文件 SHA、PNG SHA、名称、尺寸、CRC、失败原因；CDN 与 ROM 分层。现存 R77/R80/R82/R84 有固定路径/数量假设；执行参数和顺序以相应 workflow 为准。

数据库归档：`assets/evidence/rom-database/r77-acnh303-native-item-villager.sqlite3.zst`、`r80-acnh303-multilingual-clothing-enriched.sqlite3.zst`、`r82-acnh303-villager-provenance.sqlite3.zst`、`r84/`。部署采用 web14 的 items_core_v2.json、villagers_core_v2.json 与 28 个 locale 分片；完整研究库和网页启动包分开。参见 [web14 交付说明](23-Web-14Locale-Item-Villager-Export.md)。

## 5. 新版本更新 SOP（不依赖 NCA 名称的第一步）

新增 [resource_upgrade_inventory.py](../Scripts/resource_upgrade_inventory.py)，对明确指定的已解包 RomFS 生成稳定相对路径、大小、SHA256、分类的 JSON，并比较新增/删除/变化。覆盖全部 BCSV、Message 资源、目标 Layout 图标；不执行纹理解码，不宣称自动完成版本迁移。

```sh
python Scripts/resource_upgrade_inventory.py scan --romfs /path/to/old/romfs --version 3.0.3 --out /tmp/old.json
python Scripts/resource_upgrade_inventory.py scan --romfs /path/to/new/romfs --version NEW --out /tmp/new.json
python Scripts/resource_upgrade_inventory.py diff --old /tmp/old.json --new /tmp/new.json --out /tmp/diff.json
```

1. 使用完整合并更新后的 RomFS（不是只含 patch 的残缺文件树）；记录 game version、BuildID、来源 SHA、源提交与工具版本。
2. 扫描旧/新版本，查看各类新增、删除、修改；缺失目录或空分类先排查解包，不把缺失当游戏移除。
3. 在新分支参数化旧脚本 NCA、版本号、基线数量、输出路径和依赖；检查全量 Git tree 未截断、路径大小写；旧版游标不能续跑新版。
4. 解码改变的 BCSV，核对表头、字段哈希、类型、宽度、记录大小、主键唯一性及引用关系；重新解析受影响的语言包。保留原始文本与控制码。
5. 图标按源 SHA 和转换器版本复用未变文件；对新增/改变的源重新提取、校验 BRTI、PNG、像素和 alpha；删除需确认不被其他资源引用。
6. 重建 item/NPC/locale/image 关联、改造/配方、SQLite 和 web14 输出。比较 ID、locale、关系、图像缺失与候选覆盖变化。执行 SQLite integrity_check、独立图片审核、BCSV 字节证明；仅通过后发布。
7. 发布版本清单与变更报告，保留旧版本和可回滚的部署产物。不能把 3.0.3 的 11178/417/14 等硬编码成未来版本预期值。

验收建议：按家族统计 source/decoded/failed、PNG SHA/CRC、重复及孤儿资源；检查每个新 item ID 的 locale 记录和候选/缺失状态、每个 NPC 的图像家族、主外键及源文件 hash；无声跳过、假占位、未经确认的同名替代都应失败或进入明确的待核查清单。

本手册整合既有证据和工具，不声称此次重新转换所有原版素材，也不声称未来版本的固定路径脚本已完成参数化。

## 6. BCSV 结构差异专项（V1.1）

```sh
python Scripts/resource_upgrade_bcsv.py --old-romfs /path/to/old/romfs --new-romfs /path/to/new/romfs --out /tmp/bcsv-schema-diff.json
python -m unittest discover -s Scripts -p test_resource_upgrade.py -v
```

按相对表路径、CRC32 字段哈希、顺序、偏移、推断宽度、记录长度和数量比较，输出新增/删除表、新增/删除字段、字段变化及内容变化。行数变化而字段结构不变归入 content_changed。schema_changed 必须人工核对下游字段映射。BCSV 不编码业务类型，width_hint 不能当作类型证明；重复哈希、非法偏移、截断等直接失败，不输出假成功。此工具只检查结构，不证明字段语义或逐条记录的业务变化。

专项 CI：[acnh-resource-upgrade.yml](../.github/workflows/acnh-resource-upgrade.yml)，Windows/Linux × Python 3.11/3.13 合成回归，另有三个 3.0.3 原版 BCSV 与既有解析器对照。未来版本必须以实际新 RomFS 运行并审核报告，不能把合成测试当作新版本真实验收。

## 7. V1.2 记录级更新检查

V1.1 的 CI #46441160068 五个 job 均成功。新增工具：

```sh
python Scripts/resource_upgrade_records.py --old OLD/Bcsv/ItemParam.bcsv --new NEW/Bcsv/ItemParam.bcsv --key-hash 54706054 --out item-diff.json
python Scripts/resource_upgrade_msbt.py --old-romfs OLD --new-romfs NEW --out message-diff.json
```

- BCSV 使用已验证的 unsigned little-endian 主键 CRC32；ItemParam 为 54706054。字段结构变化时拒绝自动记录比较；重复键或缺键直接报错。行排序单独报告；首四字节为行 bookkeeping 不计入 payload 差异。新增/删除 ID 和变化字段的原始 hex 独立保存。其他表必须先证明主键与宽度，不能套用 ItemParam 主键。
- MSBT 以 archive/member/label 为身份，同一 TXT2 index 的多个 alias 保留；比较原始 TXT2 字节区间 SHA 而非有损 Unicode 转换，保留控制码差异检测。Index 移动、无标签记录、其它 section 和新增/删除 member 分开。原始区间可能包括终止符或 padding，raw_span_changed 不等价于实际显示文本变化；报告不直接输出游戏文本。未变化包以 SHA 跳过。支持 Message 下所有 *.sarc.zs，不含 App.msbp。
- 新增 10 项合成测试，以及 11178 个原版道具主键、14 个 String 包/1862 MSBT 的真实自比较 CI；实际跨版本验收仍需新版本 RomFS。

## 8. V1.3 原版图片跨版本增量转换与缓存

V1.2 #46445399252 六个 job 全部通过。新增独立入口，不修改原有历史专项的 NCA 路径或输出。先从已有 3.0.3 RomFS 建立缓存，再用新版本 RomFS 和相同工具运行：

```sh
python Scripts/resource_upgrade_images.py --romfs OLD --wimgt /path/to/wimgt --cache cache --out png/3.0.3 --report images-303.json
python Scripts/resource_upgrade_images.py --romfs NEW --wimgt /path/to/wimgt --cache cache --out png/NEW --report images-new.json
```

五个 Layout 家族按原版相对路径发现，FtrIcon 包含海报和照片道具；分家族输出，杜绝同名跨家族覆盖。严格仅接受单 BNTX、单 BRTI 且名称精确匹配。多纹理、错误名称或无 BNTX 失败，需单独研究；不生成占位图。支持 --source 精确选择和 --limit 试运行，报告标记 partial；全量扫描不代表所有 UI 动态合成。输出目录按版本隔离，不自动删除旧资源。缓存命中必须重新核验 PNG SHA、CRC、完整像素。缓存命名空间绑定 wimgt 二进制 SHA、相关脚本 SHA、Python/平台/依赖版本；外部动态库变化需另行控制。缓存应由可信本地流程维护，非对抗性签名证明。

缓存层 1：原始 .zs SHA→来源索引，未变化则跳过解压与转换。缓存层 2：BNTX SHA→PNG，外层压缩容器变更但 BNTX 完全一致则跳过纹理解码。PNG 相同不表示所有原始源语义相同。旧 R73 已有 PNG 还未导入此缓存，首次建立可能需要全量解码；不要将历史 PNG 直接当作新缓存。现阶段只支持单进程使用同一缓存；后续再做并行、锁和旧证据迁移。

专项 CI [acnh-resource-upgrade-images.yml](../.github/workflows/acnh-resource-upgrade-images.yml)：Windows/Linux 7 项合成回归、真实 3 个原版源冷启动/换目录缓存命中。新版本尚未实际验证。

## 9. V1.4 历史图片证据复用及 CI 修复

V1.3 全局 CI 6/6；图片专项 Windows 路径规范化错误、旧 nightly 下载 404。修复 source_list 根路径解析，改用 nintoolbox 稳定 v1.2 Linux x86_64 发行包，固定 SHA256 7000aa867e1e78cf462d66405c3478559cd1d4149b1d2cbddb2afe813a6f0cfd（GitHub release asset digest），不是任意最新 nightly。

历史复用入口：

```sh
python Scripts/resource_upgrade_legacy_images.py --repo /path/to/ACNH_Resources --romfs /path/to/NEW --out /path/to/historical-png --report /path/to/historical-report.json
```

读取 rom-items batch、rom-villager batch 和 native-layout-batches 三类历史证据；原始源 SHA、实际 BNTX 单纹理及 BRTI 名、历史 PNG SHA/尺寸/CRC/完整像素逐项验收。已有 BNTX hash 的证据必须匹配；旧 item batch 未保存 BNTX hash，因此本轮重新抽取并记录。复用输出与当前 decoder fingerprint cache 分开，不将历史 PNG 冒充新版解码结果；源变化或缺失证据/PNG 明确标记 needs_decode，冲突及损坏标记 failed。支持 --evidence 和 --source 选择。历史输出不可覆盖原仓库或 RomFS；同一目录不适合并行写。专项 CI 先验证两个真实原版资源；未执行历史全量迁移，后续补齐其它历史证据 schema 与全量审计、统一 pipeline。

## 10. V1.5 统一升级审计与全量历史图片审核

历史工具增加 --audit-only，不复制 PNG 即可核验全量原版源和历史证据。报告明确 needs_decode 和 failed；完整 CI 目标五家族 32626 个不同原版源（32145+481，海报和照片道具属于 FtrIcon）。这不是实际成功复用数量，待 CI 验证。

```sh
python Scripts/resource_upgrade_legacy_images.py --repo REPO --romfs NEW --audit-only --report /tmp/history.json
python Scripts/resource_upgrade_pipeline.py --old-romfs OLD --new-romfs NEW --old-version 3.0.3 --new-version NEW --historical-report /tmp/history.json --out /tmp/upgrade-NEW
```

输出 old/new-inventory、resource-diff、bcsv-schema-diff、item-record-diff（结构兼容时）、message-diff、image-queue 和 upgrade-manifest。历史报告可省略，此时所有新版本图片进入当前解码器/缓存队列；提供历史报告必须覆盖全部新版本图片且已复用项源 SHA 与新清单一致。历史失败单独 manual_review；不自动把错误图片当作可复用。队列包含新增/变化/未变源及删除列表；删除仅记录，不操作旧资源。统一入口当前仅审计和计划，不执行实际图片转换、SQLite 重建或发布；publication_ready 始终 false。用新目录运行，失败阶段写入 manifest，避免部分输出冒充完整。当前假设 RomFS 在运行期间不被修改。

CI: [acnh-resource-upgrade-full.yml](../.github/workflows/acnh-resource-upgrade-full.yml)。合成队列测试和真实全量历史审计独立运行；报告作为 artifact，不改动原始素材。全量扫描的网络、磁盘和运行时间由 CI 实际结果确认。

## 11. V1.6 资源执行、SQLite 与 14 地区 JSON

V1.5 全量历史审核 CI #46453855548 真实结果：32626 个源，32207 historical_png_reused，419 needs_decode，0 failed。新增 resource_upgrade_execute_images.py 校验完整队列和源 SHA，重新核验历史证据或调用当前 BNTX 两级缓存；失败/人工审核不标记完成，原版不被修改。

resource_upgrade_catalog.py 从新 RomFS 直接重建 SQLite，旧 RomFS 七张必要 BCSV 的结构必须一致；输入基线应是已验证版本。保存全部七表原始行 bytes、字段哈希/偏移及解析值，解析 14 String 包，直接 ID suffix 和村民 label 关联，衣服 group 仅候选，未关联保持 null。输出 3 个 core JSON 和 28 个 locale JSON、SQLite、哈希 manifest。新 schema 不是 R82/R84/Web14 的完全兼容替代；未移植全部旧业务字段、运行时证据、特殊 NPC 名称映射或图片绑定，MSBT 文本解码仍沿用历史解析器。不能据此直接替换现有网站。版本兼容/发布仍需独立验收。

Windows 入口（先安装 Scripts/requirements-media.txt 依赖，并准备已核验 wimgt）：

```powershell
.\\Scripts\\Update-ACNHResources.ps1 -OldRomFS D:/RomFS_303 -NewRomFS D:/RomFS_NEW -OldVersion 3.0.3 -NewVersion NEW -Output D:/ACNH_Upgrade_NEW -Cache D:/ACNH_Cache -Wimgt D:/tools/wimgt.exe
````

入口依次执行历史审核、统一审计、SQLite/JSON、图片队列；输出必须新目录，任一阶段失败停止。未自动发布或回滚。CI 独立验证真实 3.0.3 数据库/28 shards、两张真实历史图片队列与 stale 拒绝、PowerShell 语法；尚非全量 Windows E2E 验收。

## 12. V1.7 NPC 复合主键和剩余原版图片转换

V1.6 CI #46455478070：图片执行器、PowerShell 语法成功，数据库实际失败于 duplicate NPC ResName。真实原版 SpNpcParam 74 行但仅 72 不同 ResName，NpcSpTkk/NpcSpRcm 各重复两条。新版 catalog-v2 用 (npc_type,source_index) 作为 NPC 及语言关联键，ResName 非唯一索引；普通 NPC key 仍要求唯一。JSON NPC shard 增加类型/源行号，原版行完整保留。新增 kind 表保留分类 ID、原始堆叠 u16/s16、候选容量、18 个原版规则标记；负数哨兵不推断容量。仍不是运行时拾取证明。CI 加入 74/72、两组重复值、5838 普通村民精确语言链接和外键专项验收。

新增 resource_upgrade_pending_images.py 只执行完整历史报告中 needs_decode 的源；已复用项重新校验源 SHA，拒绝缺失/重复源或历史 failed。真实剩余 419 个源为历史基线，CI 重建审核并对实际剩余集合调用固定稳定解码器。多纹理、名称不一致仍显式失败并保留报告及成功图片 artifact；不自动提交图片，不将未成功记录当作已转换。此次尚未取得实际转换结果。

## 13. 中文字段说明与完整道具元数据

V1.7 SQLite/14 地区 JSON、图片执行器、PowerShell 语法专项 3/3 已通过。新增 [metadata/item-field-dictionary.json](../metadata/item-field-dictionary.json) 与 CSV 字段字典，含 255 个字段（7 个原版表），ItemParam 107 字段完整保留、未实名字段标记 unknown_keep_raw；18 个 ItemKind 原版行为字段 CRC32 固定并独立复算。分类中文是便于维护的人工翻译，非官方名称。分类关联优先使用原版基础标签 CRC32，不使用名称前缀推断。

Windows 一键入口新增 item-metadata 阶段。输出 items.csv（完整原始字段+14 地区名称+属性）、items.json（原始行/字段 Hex、语言来源）、item_metadata.sqlite3、item_kinds.csv/json、field_dictionary.csv/json、manifest.json。价格保留原始 Price s32/u32，不冒充买入或卖出价格；尺寸为名义尺寸；堆叠负数哨兵不当容量。原版分类行为标记不代表实时拾取许可。CI 生成全量产物并上传 artifact，尚未通过此轮验收，不直接推入历史资源目录。

补充：全量道具宽表 186 列提供 item_columns_zh.csv/json、SQLite export_column_dictionary 及 items.zh-CN.csv（稳定英文键｜中文说明双语列头，UTF-8 BOM 便于 Excel），保留原有机器可读 items.csv。

## 14. VillagerMetadataCore 中文村民元数据库

新增 resource_upgrade_villager_metadata.py 和 metadata/villager-field-dictionary.{json,csv}。从六张原版表保留 192 个原始字段及全部行 bytes；普通 417、特殊 74（重复 ResName 不去重），14 地区语言来源 MSBT label/member/archive SHA。复用 R91 原版 Looks/Race CRC 关联与 R92 爱好候选、联动分组；中文译名并非官方本地化；未知特殊 NPC 名称、招募资格不编造。图片通过历史 audit 报告及实际源 SHA 精确连接，保留未连接素材。输出 villagers.csv/zh-CN.csv/json、npcs_all、14 locale shards、field_dictionary、columns_zh、npc_image_sources、villager_metadata.sqlite3 与 manifest；接入 Windows 入口。CI 目标 5838 普通村民原版名称，35 种族、8 Looks、6 hobby、1934 原图来源，待实际验收。

## 15. MetadataCore 全字段双语导出

上一轮 #46459375408 三项 CI 已通过，普通村民名称 5838，原图来源 1934、关联 1913 条；#46456354182 剩余 419 个源均实际 decoded。新增 resource_upgrade_full_metadata.py，读取已通过来源 SHA 和 SQLite integrity 的两套元数据库，生成独立 metadata-full/。13 张原版表的 447 个字段均独立成列；3 张全量宽表 items_full、villagers_full、special_npcs_full 分别 186/115/105 列，普通和特殊 NPC 不混合字段域。每张表均有机器 CSV、英文键｜中文说明 CSV、内嵌 schema 的 JSON、统一 metadata_full.sqlite3 物理表。每个 SQLite 表及视图所有列在 column_dictionary 逐一登记；native_field 与 native_row 保留原版字段字节视图 raw_<Table>_fields。未知字段仍用 hash 名称和中文未恢复说明；不会捏造语义。字段文本保留原始解析值而非猜测类型。JSON null/SQLite NULL 在 CSV 中显示空值，空文本与 null 需用 JSON/SQLite 区分。CI 逐单元格核对 JSON、双语 CSV 和 SQLite，新增专项尚待验收。

## 16. 字段中文说明与原版多语言文本分层

用户确认：稳定英文键/原版字段名只需中文说明，不必翻译成 14 种语言；游戏原版有本地化文本才保留全部地区语言，不人工生成伪原版名称。V1.1 全字段 CI #46460248877 3/3，全局 #46460249016 6/6 通过，完整产物 artifact 15398311311。

新增 resource_upgrade_npc_text.py，直接使用已验证 catalog.sqlite3 中原版 Npc/*.msbt 文本。R76 已记录 STR_NNpcPhrase 每语言 417 条和 STR_SNpcName 每语言 74 条；新增导出全部原版 label、文本、控制码解析状态及语言包 SHA，并尝试普通村民口头禅精确 label 关联；特殊 NPC 仅唯一资源 key 精确 label 候选，重复资源名留待研究，不使用行号猜测。输出 npc_original_text 和 npc_text_links 的 CSV/双语 CSV/内嵌中文 schema JSON、SQLite 与 column_dictionary，接入 Windows 入口。具体关联成功率待本轮 CI，不能把原版文本条数当作已关联人数。

## 17. 原版字段实名证据与 NPC Label 修复

V1.2：复用 Research/ItemMetadataReadable/ItemParam.field_dictionary_v11.json（CRCPedia 1.6.0，CC BY 4.0，https://alexislours.github.io/crcpedia/tables/ItemParam.html），逐字段 CRC32、offset/span 匹配后把 91 个名称及中文说明写回正式字典，16 未命名，5 个声明宽度与区段不一致仍保留完整 span。稳定导出键不改名。NPC 旧版字段候选来自 https://wuffs.org/acnh/bcsv_140/html/NmlNpcParam.html 的历史字段表头，仅用候选名称复算当前原版 CRC32；新增匹配包括 Color1/2、Social、Hobby、NpcLooks、WallType/FloorType、RainHat/RainWare、Label 等，不证明运行时含义。原版 SpNpcParam 的 Label (string8, 2F1B930D) 有 74 个唯一值，ResName 只有 72 个。例 tkkA/tkkB 对应相同 ResName、rct/rcm 对应相同 ResName。catalog-v3 使用真实字节的 Label 匹配原版 NNpc/SNpcName MSBT；普通和特殊角色都按原版 Label 关联，仍不推断运行时敬称。CI 要求普通 5838、特殊 1036 条精确关联，尚待真实验收。

实名导出扩展：resource_upgrade_named_metadata.py 生成 ItemParam_named、NmlNpcParam_named、SpNpcParam_named、RecipeCraftParam_named 独立实名列（未知保持 hash 名称），CRC32 重新复算；可确定的等宽 s16/s32/u8/f32/string/hash 值按原始字节类型解读，类型跨度冲突保留完整 Hex。DIY 14 个原版字段从已验证 RecipeCraftParam 静态布局复用，6 槽完整导出，65534+0 为空；recipe_outputs、recipe_slots、recipe_ingredients、recipe_item_names 使用实际原版 Item ID 和 14 地区名称证据。CI 目标 924 配方、1809 材料、3735 空槽，未确认实际产出数量保持 null。所有表同步 CSV、JSON、SQLite 和中文字段说明，旧宽表稳定键不改名。

## 18. 原版枚举域与剩余字段研究

上一轮 #46542880050 3/3 与 #46542880324 6/6 通过，实名 DIY artifact 15436184942。新增 resource_upgrade_enum_metadata.py 复用 ItemResourceCore V1.2 13 个限定字段域（颜色、来源、服装信息、UI、动作等）及 ItemVariantCore 历史 selector channel 对；从新原版 BCSV 重新读取，不全局猜测 hash。输出 enum_domain_rows、item_enum_links、npc_color_candidates、item_remake_links、remake_selector_channels、unknown_field_values、original_localized_text 的 CSV/JSON/SQLite 与中文说明。Npc Color1/2 (0..13) 对 ItemColor ID 只作候选；服装偏好 5EF86F1F/195815CF 各六种值，不认定语义。NpcReleaseType u32 CRC 复算等于 1C57897D，原版 0/1/2/3 分组 407/6/2/2；仍为名称候选而非已证明实名。全部 16+10 未知字段按完整原始字节统计值频率，保留跨度。原版颜色/服装主题/改造/服装组颜色 MSBT 文本独立导出，不把文本标签强行关联。改造 ID 原始 s16 精确 ID 关联与全 8 槽原始选择器通道，不证明默认变体或合法组合。接入 Windows Pipeline；本轮专项待 CI。

## 19. 改造有效静态槽与原版名称候选

V1.3 枚举 CI #46544849925 3/3，全局 #46544850014 6/6。145314/145314 限定 CRC 关联，1785 改造 ID 精确关联、9393 负数哨兵。V1.4 复用原版 01AD7260 / 01AFCFA0 成功路径读取 B0304B0D / 0CB402A3 有符号低字节：小于 8 时加一（FF -> 0），否则 0。原版 1306 条数据重算 Body 6579、Fabric 1578，恰等于原版对应 MSBT 单语文本数，但不证明一一对应。新增 resource_upgrade_remake_preference.py 将有效槽、父 Item ID / reverse item ID 后缀候选、14 地区原版名称、双颜色 ID/行序映射、417 个六值域字段记录全部输出 CSV/JSON/SQLite 与中文说明。保留所有歧义，不推断运行时合法性；计数公式仅有历史 3.0.3 静态证据，新版本需验证。接入 Windows 一键入口，专项待 CI。

原版消费者专项 acnh303_preference_native_evidence.py：使用历史已锁定 NSO/ELF SHA、逐页原版代码匹配，扫描 16+10 未知字段、Color1/2、改造计数字段及 RemakeID 的 MOVZ/MOVK 候选，保留指令字节、寄存器中间写入、附近比较/调用；扫描原版字符串候选并复算 CRC；重定位 ItemColor 15 标签表分别对照 BCSV 行序和 ID 序。候选不是完整 CFG 或 NPC 消费者语义证明。独立 CI 导出 CSV/JSON/SQLite 中文字段说明；3.0.3 专项证据不自动用于新版 ELF。颜色/服装文本允许地区标签差异，仅改造两文本域要求已知标签一致性。

V1.4 真实验收：#46546002083 3/3、#46546002127 6/6。1306 改造、8157 有效静态槽均有唯一 ID 后缀标签，6579/1578 不同标签，114198 地区语言关联。结果已纳入后续回归门槛。#46546166068 原版 NSO/ELF 专项通过，5EF86F1F 有7处、195815CF 有6处常量形成候选；Color1/2 有9/7处。英文颜色重定位表 0x04938100、日文 0x04A17C60 与 BCSV 行序完全一致而非 UniqueID 序；NPC 读取索引与该表的完整数据流尚未证明。新增 focused_consumer_candidates 从 Git 树定位最近前置历史 C 入口候选，并回读真实文件的正/负十六进制常量上下文、文件 SHA；最近函数入口不当作真实边界。新专项待 CI。

## 20. V1.5 原版评分与通用布料

详见 [ACNH_METADATA_V15_PREFERENCE_PATTERN.md](ACNH_METADATA_V15_PREFERENCE_PATTERN.md)。ItemUniqueID CRC 名称候选入正式字典，220 图案及12分类接入现有三格式导出，运行时选择仍未知。