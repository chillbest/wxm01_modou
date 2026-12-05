# 数据库结构说明

正式库modou已应用0024。本文按0024记录四张业务表，并注明0022与0023的差异。主键为BIGINT自增，外键均不自动级联删除。默认值栏“无”表示无数据库默认值。

## 1. game_product_config：游戏产品配置表（GPC）

保存游戏内容版本及游戏平台；地区版本由报价表记录。

| 字段名 | 含义 | 类型 | 可空 | 默认值/约束 |
| --- | --- | --- | --- | --- |
| `gpc_id` | 产品配置ID | BIGINT | 否 | 自增主键 |
| `name_zh` | 中文标准名 | TEXT | 否 | 无；普通索引 |
| `name_en` | 英文标准名 | TEXT | 是 | 无；普通索引 |
| `bangumi_id` | 当前产品的Bangumi Subject ID | TEXT | 是 | 无；参与联合唯一约束 |
| `bangumi_main` | 主版本或合集组成游戏的Bangumi Subject ID | TEXT | 是 | 无；单ID或以竖线分隔的多ID，无外键 |
| `note` | 产品备注 | TEXT | 是 | 无 |
| `display_name` | 显示名称 | TEXT | 是 | 无；为空时显示name_zh |
| `outlink` | 产品外链 | TEXT | 是 | 无；完整HTTP/HTTPS URL，参与联合唯一约束 |
| `type` | 产品类型 | TEXT | 是 | 无；限定值见后文 |
| `platform` | 游戏平台 | TEXT | 否 | 无；例如PS5、PS4、Switch 2，无枚举检查 |
| `sources_id` | 首次创建记录的来源ID | BIGINT | 否 | 无；外键→data_source.sources_id |
| `game_summary` | 游戏简介 | TEXT | 是 | 无 |

## 2. game_alias：游戏别名表

保存名称与GPC的对应关系，每个别名只能关联一个GPC。

| 字段名 | 含义 | 类型 | 可空 | 默认值/约束 |
| --- | --- | --- | --- | --- |
| `alias_id` | 别名记录ID | BIGINT | 否 | 自增主键 |
| `gpc_id` | 所属产品配置ID | BIGINT | 否 | 无；外键→game_product_config.gpc_id |
| `alias` | 游戏别名或原始名称 | TEXT | 否 | 无；全表唯一，普通索引 |
| `sources_id` | 首次创建记录的来源ID | BIGINT | 否 | 无；外键→data_source.sources_id |

## 3. data_source：数据来源表

保存文件、帖子及采集解析信息，供GPC、别名和报价引用。

| 字段名 | 含义 | 类型 | 可空 | 默认值/约束 |
| --- | --- | --- | --- | --- |
| `sources_id` | 来源ID | BIGINT | 否 | 自增主键 |
| `file_name` | 来源文件名、路径或URL | TEXT | 否 | 无；允许重复 |
| `published_at` | 来源发布日期 | DATE | 是 | 无 |
| `parse_at` | 新网页TXT批次整批解析完成时间；历史审核批次保留创建时间 | TIMESTAMPTZ | 是 | 当前时间；采集记录可空 |
| `review_batch_id` | 动态审核批次标识；复用采集来源时指向最新解析批次 | TEXT | 是 | 无；非空值唯一 |
| `post_id` | 帖子ID | TEXT | 是 | 无；非NULL值唯一 |
| `post_modified_at` | 平台返回的修改时间（不保证为作者最后编辑时间） | TIMESTAMPTZ | 是 | 无；保留元数据，不参与去重 |
| `title` | 帖子标题 | TEXT | 是 | 无 |
| `author_name` | 博主名 | TEXT | 是 | 无 |
| `post_url` | 帖子链接 | TEXT | 是 | 无 |
| `collected_at` | URL正文成功保存为本地TXT的时间 | TIMESTAMPTZ | 是 | 无 |
| `parse_status` | 解析与入库状态 | TEXT | 是 | 默认未解析；0023起允许采集内容Error，0024起允许完全入库 |
| `count_total` | 有效解析条目总数，含黑名单 | INTEGER | 是 | 无；未知为NULL |
| `count_imported` | 已成功入库或已存在对应报价的条目数，不含黑名单 | INTEGER | 是 | 无；未知为NULL |
| `count_ban` | 被黑名单跳过的条目数 | INTEGER | 是 | 无；未知为NULL |

## 4. m_low_record：报价记录表

保存产品的地区版本、获取方式及日期对应的人民币报价；游戏平台通过GPC读取。

| 字段名 | 含义 | 类型 | 可空 | 默认值/约束 |
| --- | --- | --- | --- | --- |
| `record_id` | 报价记录ID | BIGINT | 否 | 自增主键 |
| `gpc_id` | 产品配置ID | BIGINT | 否 | 无；外键→game_product_config.gpc_id |
| `sources_id` | 报价来源ID | BIGINT | 否 | 无；外键→data_source.sources_id，普通索引 |
| `region` | 地区版本 | TEXT | 否 | 无；例如港版、日版、欧版、国行、韩版、美版 |
| `lowprice_cny` | 人民币报价金额 | NUMERIC(10,2) | 否 | 无；大于0 |
| `lowprice_method` | 报价获取方式 | TEXT | 否 | 无；禁止空白，无枚举检查，直接购买存“直接购买” |
| `lowprice_date` | 报价日期 | DATE | 否 | 无 |

## 5. 约束与索引

以下列出非主键、非外键的约束及显式索引。所有唯一约束采用PostgreSQL默认NULL语义：含NULL的键值允许重复。

| 表 | 名称 | 定义 |
| --- | --- | --- |
| game_product_config | `uq_gpc_bangumi_platform_outlink` | UNIQUE(bangumi_id, platform, outlink) |
| game_product_config | `ck_gpc_type` | type仅允许Base、rebase、Expansion、母子集、合集；允许NULL |
| game_product_config | `ix_gpc_name_zh` | INDEX(name_zh) |
| game_product_config | `ix_gpc_name_en` | INDEX(name_en) |
| game_alias | `uq_alias` | UNIQUE(alias) |
| game_alias | `ix_alias` | INDEX(alias) |
| data_source | `uq_source_review_batch` | UNIQUE(review_batch_id) |
| data_source | `uq_source_post_id` | 0022及此前使用UNIQUE(post_id)，允许多条NULL |
| data_source | `uq_source_active_post_id` | 0023部分唯一索引：非空post_id在状态有别于采集内容Error时唯一，NULL状态视为有效来源 |
| data_source | `ck_source_parse_status` | 允许未解析、解析中、已解析和NULL；0023起允许采集内容Error，0024起允许完全入库 |
| m_low_record | `ck_positive_price` | lowprice_cny > 0 |
| m_low_record | `ck_price_method_nonempty` | length(trim(lowprice_method)) > 0 |
| m_low_record | `ix_price_lookup` | INDEX(gpc_id, region, lowprice_cny, lowprice_date) |
| m_low_record | `ix_price_source` | INDEX(sources_id) |

报价表无去重唯一约束，数据库允许重复报价。

## 6. 字段值与关系说明

### 产品类型与主版本

| type值 | 含义 |
| --- | --- |
| `Base` | 标准主版本 |
| `rebase` | 同一游戏的增强或修订内容版本，不包含可识别的剧情扩展包 |
| `Expansion` | 内容扩展（剧情DLC） |
| `母子集` | Base/rebase与Expansion组成的产品合集 |
| `合集` | 不同游戏产品的合集 |

类型值区分大小写，NULL表示未分类。bangumi_main可为NULL、单个正整数ID或以竖线分隔的多个ID；多ID保存时去重。主版本可引用自身ID，子版本引用主版本ID，合集可记录平等组成游戏的ID；不要求被引用游戏已存在于GPC表。

### 来源字段

- file_name兼容文件名、相对路径、完整URL及“手动插入”。
- published_at仅保存日期；URL来源为发布日期，TXT来源为标题表达的日期，未知留NULL。
- 新网页TXT批次整批完成时，将解析完成时间写入原采集来源的parse_at。历史审核或其他入口沿用原时间规则。
- review_batch_id使用8位小写十六进制标识，兼容历史32位标识。复用采集来源时，审核批次各自保存绑定的sources_id，来源表仅记录最新解析批次。
- parse_status默认“未解析”，允许NULL；历史NULL表示状态未知。0023允许将正文有误的采集标为“采集内容Error”并保留历史关联。同一帖子可留存多次失败及一条有效来源。

### 表间关系与保留值

- 一个GPC可关联多条别名和报价；每条别名、报价各关联一个GPC。
- 一个来源可关联多条GPC、别名和报价；各记录通过sources_id关联来源。GPC与别名保留首次创建来源，后续资料更新不覆盖。
- gpc_id=-1为黑名单专用GPC，name_zh为“【黑名单占位】”、platform为“blacklist”；其别名表示黑名单名称，不用于正常产品报价。

## 来源条目计数（0020）

三项按来源内条目计数，重复名称逐条计；均非负，count_imported+count_ban≤count_total。历史值不回填；NULL表示未知，0表示已统计为零。动态审核解析发布/完成、重复及黑名单刷新、人工加黑名单、单条/批量入库时核对。count_imported包含已有对应报价的条目，不按本次新增报价行数统计。未解析的手动/目录来源不推测总数。
