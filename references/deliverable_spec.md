# 最终交付物规范（Final Deliverable Spec）

本文件定义 `book_preannotation_skill` 的**标准最终产物**形态。无论哪本书，只要跑完标注，交付给用户的"最终那一张表"都应是本规范描述的结构——中文表头、实体/事件按中文分类展开为多 sheet 的整合总表。

落地参考：对《江南：中国文雅的源流》（文化史，893 实体）的标注即按此形态产出，并经 jsonschema 校验通过。

---

## 一、最终产物清单（每次标注都必须生成）

```text
annotation_output/
  book_annotation_result.json   # 主标注源文件（符合 schema/book_preannotation_schema_v1.0.json）
  annotation_master.xlsx        # 【最终整合总表】一表统领全书标注，中文分类展开
  entity_inventory.xlsx         # 实体分类分表（中文 sheet 名）
  book_type_report.md
  annotation_summary.md
  review_queue.csv
  # 顶层新数组的独立 CSV（中文表头，utf-8-sig）
  entity_inventory.csv
  relation_inventory.csv
  events.csv
  alias_mapping.csv
  quantities.csv
```

数据底座是 `book_annotation_result.json`；所有 Excel / CSV 均由它生成，可复跑。

---

## 二、`annotation_master.xlsx`（最终整合总表）结构

共 `11 + 分类数` 个 sheet，全部**中文表头**、首行冻结、列宽自适应。

| Sheet | 内容 | 数据来源 |
|---|---|---|
| `目录` | 全局概览：schema版本 / 各数组行数 / 实体分类分布 / 事件分类分布 / 工作表索引 | 统计生成 |
| `实体` | 全部实体（含 original_excerpt、source_section_id、frequency、field_confidence、aliases） | entities[] |
| `人物` `地点` `概念` `机构` `时间` `作品典籍` | 按 `entity_type` 拆的 6 个中文分类子表 | entities[] 过滤 |
| `关系` | 关系三元组（含原文摘录、字段级置信度） | relations[] |
| `事件` | 全部时序事件（含分类、preceding/resulting_state、实体关联） | events[] |
| `政治军事` `文化出版` `对外交流` `制度科举` `其他` | 按 `event_category` 拆的事件分类子表（分类值即 sheet 名） | events[] 过滤 |
| `别名映射` | 别名/同义词体系 | alias_mapping[] |
| `定量数据` | 高置信定量指标 | quantities[] |

> 实体分类 sheet 名固定；事件分类 sheet 名 = `event_category` 的实际取值（已是中文，如政治军事/文化出版/对外交流/制度科举/其他；若图书无某类则不生成该表）。

---

## 三、中文表头映射（权威，落库前以此为准）

### 实体表（标注ID / 实体ID / 实体类型 / 提及文本 / 规范名称 / 分类 / 置信度 / 来源章节 / 来源页码 / 出现频次 / 别名 / 字段级置信度 / 原文摘录 / 复核状态）
键序：`annotation_id, entity_id, entity_type, mention_text, canonical_name, category, confidence, source_section_id, source_page_id, frequency, aliases, field_confidence, original_excerpt, review_status`

### 关系表（关系ID / 主体实体ID / 关系谓词 / 客体实体ID / 主体提及 / 客体提及 / 置信度 / 来源页码 / 原文摘录 / 字段级置信度 / 复核状态）
键序：`relation_id, subject_entity_id, predicate, object_entity_id, subject_mention_text, object_mention_text, confidence, source_page_id, evidence_text, field_confidence, review_status`

### 事件表（事件ID / 事件名称 / 事件分类 / 发生时间 / 归一化时间 / 前序状态 / 结果状态 / 主体实体ID / 原文摘录 / 来源章节 / 来源页码 / 置信度 / 复核状态）
键序：`event_id, event_name, event_category, occurrence_time, time_normalized, preceding_state, resulting_state, main_entity_id, original_excerpt, source_chapter_id, source_page_id, confidence, review_status`

### 别名映射表（实体ID / 规范名称 / 别名 / 别名类型 / 来源页码）
键序：`entity_id, canonical_name, alias, alias_type, source_page_id`

### 定量数据表（定量ID / 实体ID / 指标名称 / 数值 / 单位 / 统计口径 / 时间点 / 变动趋势 / 归因 / 原文摘录 / 来源页码 / 置信度）
键序：`quantity_id, entity_id, metric_name, value, unit, scope, time_point, trend, attribution, original_excerpt, source_page_id, confidence`

### 实体类型 → 中文分类 sheet 名（固定映射）
`PERSON → 人物`、`LOCATION → 地点`、`CONCEPT → 概念`、`ORGANIZATION → 机构`、`TIME → 时间`、`WORK_ARTIFACT → 作品典籍`

> 子表内「实体类型」列也显示中文（如 `人物`），全量「实体」表同此。

---

## 四、生成流程关键步骤（实现要点）

1. **校验前置**：用 `jsonschema` 对 `book_annotation_result.json` 校验，未通过不产出 Excel。
2. **中文表头**：按第三节映射生成所有 sheet 与 CSV 表头（CSV 用 `utf-8-sig` 防乱码）。
3. **原文摘录回溯**：若 `original_excerpt` 为空，按 `source_page_id`（`pg_0NN` ↔ `===== PAGE N =====`）从 `full_text.txt` 截取窗口（前 30 + 命中词 + 后 60 字）；命中不到则回退全文本检索；仍无则留 `null`（schema 可选）。
4. **分类展开**：实体按 6 类拆中文 sheet；事件按 `event_category` 实际取值拆中文 sheet。
5. **目录概览**：写 schema 版本、各数组行数、实体/事件分类分布、工作表索引。
6. **清洗**：用 `openpyxl.utils.ILLEGAL_CHARACTERS_RE` 清除 PDF 控制字符（换页符等），否则 Excel 写盘报 `IllegalCharacterError`。
7. **复跑校验**：Excel 生成后再跑一次 jsonschema 校验，确认 JSON 未变、文件可打开。

---

## 五、常见坑

- **Excel 占用锁**：`annotation_master.xlsx` 被 Excel 打开时 openpyxl 写盘 `PermissionError`；交付前确认文件未被占用，或提示用户关闭后覆盖（该文件为自动生成产物，无手写内容）。
- **openpyxl 新版导入路径变更（重要）**：openpyxl >= 3.1 中 `ILLEGAL_CHARACTERS_RE` 从 `openpyxl.utils.cell` 移到了 `openpyxl.cell.cell`。直接 `from openpyxl.utils.cell import ILLEGAL_CHARACTERS_RE` 会 `ImportError`。解决：
  ```python
  try:
      from openpyxl.utils.cell import ILLEGAL_CHARACTERS_RE
  except ImportError:
      from openpyxl.cell.cell import ILLEGAL_CHARACTERS_RE
  ```
- **quantities 误判**：首版易把页码（"67 两"）、年号（"1276 元"=元军）误当定量。务必用**安全单位白名单**（亩/平方公里/％/万两/万人/万户/公顷/千米…）+ 价格上下文守卫，只留高置信真值。
- **分类 sheet 名非法字符**：事件分类若含 `: / ? * [ ]` 等，落 sheet 名前需清洗并截断至 31 字符。
- **中文分类一致性**：实体类型列与 sheet 名都用第三节固定中文映射，避免同一类型出现"人物"与"PERSON"两种写法。
- **CSV 中文乱码**：CSV 必须用 `utf-8-sig`（带 BOM）编码写入，否则 Excel 双击打开时中文乱码。
- **人物正则挖掘精度低**：`XX先生/氏/公` 等模式噪声极大（约 90% 为非人名）；推荐以**字典 + find_mentions 验证**为主，正则为辅。`人名(生卒年)` 模式精度高但召回低。
- **字典可以尽量全**：`find_mentions` 会自动跳过未在全文中出现的字典条目，所以字典条目宁多勿少——通读全书后把所有可能的人名/地名/概念都填入，由验证环节过滤。
