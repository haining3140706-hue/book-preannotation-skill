---
name: book_preannotation_skill
description: 图书冷启动 AI 预标注技能。输入图书 OCR 文本 / 页面结构 / 全文本，自动完成图书类型判断、书目对象抽取（Work/Instance/DigitalFile）、章节与版面结构、通用实体与关系抽取、图表与多模态对象标注，并按图书类型加载领域扩展包（教材、医学、家谱方志、艺术、法律政策、科技工程、少儿科普、工具书、社科历史、文学），最终生成结构化 JSON、类型报告、摘要与人工复核队列。
---

# 图书完整内容 AI 预标注 Skill

## 目标

本 Skill 用于让 Codex 或其他自动化代理对一本图书进行冷启动 AI 预标注。输入可以是 OCR 文本、PDF 解析后的页面文本、章节文本、版面区域结果或人工整理的图书内容。输出应包括：

1. 图书类型判断结果；
2. Work / Instance / DigitalFile 书目对象；
3. 页面、版面、章节、段落结构；
4. 通用实体标注；
5. 图表、多模态对象标注；
6. 根据图书类型加载的领域扩展实体与关系；
7. 关系三元组；
8. 置信度、证据文本、来源位置、风险等级、人工复核状态；
9. 人工复核队列。

该 Skill 的核心原则是：**先结构化，再语义化；先高置信自动标注，再低置信进入人工复核；凡无来源证据的实体或关系不得确认为正式标注。**

---

## 输入要求

优先接受以下输入结构：

```text
book_input/
  manifest.json
  pages/
    page_000001.json
    page_000002.json
  images/
    page_000001.png
  full_text.txt
```

`manifest.json` 推荐字段：

```json
{
  "title": "书名",
  "subtitle": "",
  "author": [],
  "editor": [],
  "publisher": "",
  "isbn": "",
  "publication_date": "",
  "edition": "",
  "file_type": "PDF/OCR_TEXT/EPUB/WORD/IMAGE_SCAN",
  "language": "zh-CN",
  "page_count": 0,
  "source_files": []
}
```

`pages/page_xxxxxx.json` 推荐字段：

```json
{
  "page_id": "page_000001",
  "page_no_physical": 1,
  "page_no_logical": "",
  "text": "",
  "regions": [
    {
      "region_id": "region_000001_01",
      "region_type": "",
      "bbox": [0, 0, 0, 0],
      "text": "",
      "reading_order": 1,
      "ocr_confidence": 0.0
    }
  ]
}
```

如果只有纯文本，也应尽力完成图书类型判断、章节结构、实体与关系候选标注，但需要将 `bbox`、`page_id` 标为 `null` 或缺省，并在结果中说明定位能力受限。

---

## 输出文件

### 标准最终产物（每次标注都必须生成）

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

#### `annotation_master.xlsx`（最终整合总表，强制）

这是交付的"最终那一张表"。结构如下（全部中文表头、首行冻结、列宽自适应）：

| Sheet | 内容 |
|---|---|
| `目录` | 全局概览：schema版本 / 各数组行数 / 实体分类分布 / 事件分类分布 / 工作表索引 |
| `实体` | 全部实体（含 original_excerpt、source_section_id、frequency、field_confidence、aliases） |
| `人物` `地点` `概念` `机构` `时间` `作品典籍` | 按 `entity_type` 拆的 6 个中文分类子表（PERSON→人物 等） |
| `关系` | 关系三元组（含原文摘录、字段级置信度） |
| `事件` | 全部时序事件（含分类、preceding/resulting_state、实体关联） |
| `政治军事` `文化出版` `对外交流` `制度科举` `其他` | 按 `event_category` 拆的事件分类子表（分类值即 sheet 名，已是中文） |
| `别名映射` | 别名/同义词体系 |
| `定量数据` | 高置信定量指标 |

> 实体类型→中文分类 sheet 名固定映射：`PERSON→人物`、`LOCATION→地点`、`CONCEPT→概念`、`ORGANIZATION→机构`、`TIME→时间`、`WORK_ARTIFACT→作品典籍`；事件按 `event_category` 实际取值各拆一表。所有中文表头与映射见 `references/deliverable_spec.md`，结构示例见 `examples/deliverables_tree.md`。

#### `entity_inventory.xlsx`（实体分类分表，强制）

供只看实体的人使用：`全部实体` + 6 个中文分类子表 + `关系三元组`。

其中 `book_annotation_result.json` 必须符合 `schema/book_preannotation_schema_v1.0.json` 的结构要求；所有 Excel/CSV 均由它生成，可复跑。中文表头、中文分类名、Excel 生成流程与坑点（含 `ILLEGAL_CHARACTERS_RE` 清洗、按 `===== PAGE N =====` 从 full_text 截取 original_excerpt、quantities 单位白名单防误判）见 `references/deliverable_spec.md`。

---

## 总体流程

### Step 1：读取与标准化输入

1. 读取 `manifest.json`、页面 JSON、全文文本。
2. 将页面文本统一转换为 `Page -> Region -> Paragraph` 结构。
3. 如果输入没有明确章节结构，依据目录、标题样式、编号规则、关键词进行章节识别。
4. 保留所有来源定位信息：`file_id`、`page_id`、`region_id`、`paragraph_id`、`bbox`、`start_offset`、`end_offset`。

### Step 2：图书类型判断

必须先判断图书类型，再决定加载哪些扩展标签包。

输出结构：

```json
{
  "primary_type": "TEXTBOOK",
  "secondary_types": ["TECH_ENGINEERING"],
  "confidence": 0.86,
  "evidence": [
    "目录中出现“学习目标”“习题”“案例分析”",
    "正文多次出现“知识点”“本章小结”"
  ],
  "loaded_extension_packages": ["textbook", "tech_engineering"]
}
```

可选图书类型：

| 类型代码 | 含义 | 典型特征 |
|---|---|---|
| `TEXTBOOK` | 教材/教辅 | 学习目标、知识点、习题、答案、章节小结 |
| `MEDICAL` | 医学类 | 疾病、症状、解剖结构、病理图、检查、药物 |
| `GENEALOGY_LOCAL_GAZETTEER` | 家谱/地方志 | 宗族、世系、人物、迁徙、祠堂、地名沿革 |
| `ART` | 艺术/美术 | 艺术家、作品、流派、技法、图片较多 |
| `CHILDREN_SCIENCE` | 少儿科普 | 儿童表达、科普对象、插图、互动问答 |
| `LAW_POLICY` | 法律/政策 | 法条、政策、案例、裁判观点、适用条件 |
| `TECH_ENGINEERING` | 科技/工程 | 算法、公式、流程、系统、指标、实验 |
| `SOCIAL_SCIENCE_HISTORY` | 社科/历史 | 人物、事件、时间、地点、观点、史料 |
| `LITERATURE` | 文学作品 | 角色、情节、叙事地点、章节文本 |
| `REFERENCE_DICTIONARY` | 工具书/辞典 | 词条、释义、索引、分类检索 |
| `GENERAL` | 普通图书 | 无明显专业扩展特征 |

判断规则：

1. 优先看元数据：书名、副标题、分类、ISBN 分类、出版社分类、简介。
2. 再看目录：是否存在“学习目标、习题、案例、参考答案、实验、附录、索引”等结构。
3. 再看正文实体密度：医学术语、法律术语、家谱称谓、艺术技法、科技公式等。
4. 再看图表密度：医学图、艺术图、表格、公式、示意图。
5. 允许多标签，但必须指定一个 `primary_type`。
6. 如果置信度低于 0.65，`primary_type` 仍需给出最可能类型，但 `review_status` 设为 `needs_human_review`。

### Step 3：加载 Schema

始终加载基础 Schema：

- L0 书目对象层；
- L1 文件与页面层；
- L2 版面结构层；
- L3 内容结构层；
- L4 通用语义实体层；
- L5 图表与多模态层；
- L7 质检与复核层。

根据图书类型加载 L6 领域扩展包：

- `TEXTBOOK` -> `textbook`
- `MEDICAL` -> `medical`
- `GENEALOGY_LOCAL_GAZETTEER` -> `genealogy_local_gazetteer`
- `ART` -> `art`
- `LAW_POLICY` -> `law_policy`
- `TECH_ENGINEERING` -> `tech_engineering`
- `CHILDREN_SCIENCE` -> `children_science`
- `REFERENCE_DICTIONARY` -> `reference_dictionary`

### Step 4：抽取书目对象

生成：

- `work`
- `instance`
- `digital_file`

规则：

- 作者、主题、语言、体裁通常挂在 `Work`；
- 出版社、出版时间、版次、印次、ISBN、定价、装帧通常挂在 `Instance`；
- PDF、扫描稿、OCR 结果、页码、坐标、页面质量挂在 `DigitalFile` 或 `Page`。

### Step 5：抽取内容结构

识别：

- 封面；
- 扉页；
- 版权页；
- 前言/序言；
- 目录；
- 篇、章、节、小节；
- 段落；
- 脚注、尾注；
- 参考文献；
- 附录、索引；
- 图、表、公式、图注、表注。

章节结构应输出树状结构，并给出 `start_page`、`end_page`、`parent_id`、`title`、`level`。

### Step 6：抽取通用实体

基础实体类型：

```text
PERSON, ORGANIZATION, LOCATION, TIME, EVENT, CONCEPT, TERM, THEORY,
METHOD, POLICY, LAW_REGULATION, WORK_TITLE, COURSE, DISCIPLINE,
PRODUCT_TOOL, MATERIAL, METRIC, NUMBER, MONEY, UNIT, QUOTE,
QUESTION_TEXT, ANSWER_TEXT, CLAIM, EVIDENCE, CAUSE, RESULT
```

每个实体必须包含：

- `mention_text`
- `canonical_name`
- `entity_type`
- `source_page_id`
- `source_chapter_id`
- `source_paragraph_id`
- `evidence_text`
- `annotation_source`
- `confidence`
- `risk_level`
- `review_status`

**强制增强字段（高质量标注的硬要求）**：

- `original_excerpt`（原文摘录）：从该实体出现处截取**可直接回溯的原文片段**（建议 40–120 字上下文窗口），不要只写人工概括。例：不要写"全书相关叙述"，而要写"董其昌（1555—1636）提出山水画南北二宗论，以李思训、王维为祖"。
- `aliases`（别名/异名）：凡有俗称、古名、异译、简称的实体必须填充，如 `凤栖山` 的别名 `大山头`，`神山` 的别名 `岑山`。建议同时生成 `alias_mapping` 顶层数组，便于消歧与跨书合并。
- `source_section_id`（章节级定位）：在 `source_page_id`（如 `pg_022`）之外，追加节级定位，格式建议 `ch<NN>_sec<NN>`（如 `ch01_sec02`），做到"第几章第几节第几页"可追溯。
- `category`（二级归类）：便于分表导出，如 人物/著作器物/地点/概念/组织/时间/定量数据。
- `field_confidence`（字段级置信度，可选但推荐）：将实体级 `confidence` 拆细到各抽取字段，如 `{"name":0.95,"type":0.9,"page":0.85,"alias":0.7}`。
- `frequency`（出现频次，可选）：该实体在全书中被提及的段落/次数，用于高频实体索引。

### Step 7：抽取图表与多模态对象

识别：

```text
FIGURE, PHOTO, ILLUSTRATION, DIAGRAM, FLOWCHART, MAP, CHART,
SCREENSHOT, ARTWORK_IMAGE, MEDICAL_IMAGE, HISTORICAL_IMAGE,
COVER_IMAGE, ICON, IMAGE_OBJECT, IMAGE_REGION, IMAGE_LABEL,
ARROW_MARKER, TABLE, TABLE_TITLE, TABLE_HEADER, TABLE_ROW,
TABLE_COLUMN, TABLE_CELL, MERGED_CELL, TABLE_NOTE, FORMULA,
VARIABLE, SYMBOL, EQUATION_NUMBER, FORMULA_EXPLANATION
```

优先抽取三类高价值关系：

- `has_caption`: Figure/Table -> Caption
- `mentioned_by`: Figure/Table -> Paragraph
- `depicts` 或 `illustrates_concept`: Figure -> Entity/Concept

如果没有图片视觉内容，仅有 OCR 文本，则只能基于图题、图注、正文引用生成候选标注，`review_status` 必须设为 `pending`。

### Step 8：加载领域扩展并标注

#### 教材扩展包

实体：

```text
KNOWLEDGE_POINT, LEARNING_OBJECTIVE, KEY_TERM, EXAMPLE_PROBLEM,
CASE_STUDY, EXERCISE, QUESTION, OPTION, ANSWER, ANALYSIS,
DIFFICULTY, SKILL, ASSESSMENT_POINT, TEACHING_ACTIVITY, RESOURCE_LINK
```

关系：

```text
chapter_teaches, section_teaches, exercise_assesses,
question_has_answer, question_has_analysis, example_explains,
knowledge_prerequisite_of, knowledge_related_to, has_difficulty,
has_learning_objective, resource_supports
```

#### 医学扩展包

实体：

```text
DISEASE, SYMPTOM, ANATOMY, ORGAN, TISSUE, CELL_TYPE,
PATHOLOGY_FEATURE, EXAMINATION, MEDICAL_INDICATOR, DRUG,
TREATMENT, SURGERY, MEDICAL_IMAGE_TYPE, STAINING_METHOD,
DIAGNOSIS, RISK_FACTOR
```

关系：

```text
disease_has_symptom, disease_occurs_in, disease_has_pathology_feature,
examination_detects, examination_diagnoses, drug_treats,
treatment_for, image_depicts_anatomy, image_depicts_pathology_feature,
staining_method_used_for, risk_factor_for
```

高风险规则：凡涉及 `DIAGNOSIS`、`TREATMENT`、`PATHOLOGY_FEATURE`、`drug_treats`、`examination_diagnoses` 的关系，AI 只能生成候选，必须专家复核。

#### 家谱/地方志扩展包

实体：

```text
CLAN, FAMILY_BRANCH, GENERATION, FAMILY_PERSON, KINSHIP_TITLE,
BIRTH_DATE, DEATH_DATE, ANCESTRAL_PLACE, MIGRATION_PLACE,
OFFICIAL_POSITION, GRAVE_LOCATION, TEMPLE_HALL, FAMILY_EVENT
```

关系：

```text
father_of, mother_of, spouse_of, child_of, descendant_of,
belongs_to_clan, belongs_to_generation, belongs_to_branch,
born_on, died_on, born_at, migrated_from, migrated_to, buried_at,
held_position
```

高风险规则：亲属关系方向必须人工确认，`direction_confirmed` 默认为 `false`。

#### 艺术/美术扩展包

实体：

```text
ARTWORK, ARTIST, ART_STYLE, ART_SCHOOL, ART_TECHNIQUE,
MATERIAL_MEDIUM, ART_SUBJECT, COMPOSITION, COLOR_FEATURE,
PERIOD_STYLE, COLLECTION_INSTITUTION
```

关系：

```text
artist_created, artwork_belongs_to_style, artwork_uses_technique,
artwork_uses_material, artwork_represents_subject,
artwork_collected_by, image_depicts_artwork, artwork_created_in_period
```

### Step 9：抽取关系

通用关系：

```text
contains, part_of, follows, precedes, starts_at_page, ends_at_page,
has_title, has_summary, has_keyword, has_reference, has_footnote,
mentions, about, defines, explains, example_of, subclass_of,
part_of_concept, related_to, causes, results_in, supports, opposes,
compares_with, occurred_on, occurred_at, participated_in, worked_at,
located_in, created_by, cites, has_caption, mentioned_by, depicts,
illustrates_concept
```

关系抽取要求：

1. 每条关系必须有 `evidence_text`，且**必须包含 `original_excerpt` 原文摘录**（关系成立处的直接引用），不得仅写概括。
2. 主体和客体必须能回溯到实体、结构节点或图表对象。
3. 不确定关系不得自动确认。
4. 因果、观点、医学、法律、家谱世系关系必须进入复核队列。
5. 关系方向不确定时，`direction_confirmed=false`。
6. 推荐为关系提供 `field_confidence`（字段级置信度），如 `{"subject":0.9,"predicate":0.85,"object":0.9,"evidence":0.8}`，便于人工优先核对低分项。

### Step 10：质检与人工复核

置信度处理：

| 置信度 | 处理 |
|---|---|
| `>=0.90` | 可自动入库，但保留抽检 |
| `0.75-0.89` | 人工快速确认 |
| `0.50-0.74` | 重点复核 |
| `<0.50` | 仅作为候选提示，不入正式结果 |

风险等级：

| 风险 | 场景 | 处理 |
|---|---|---|
| `low` | ISBN、页码、作者、出版社 | 自动入库 + 抽检 |
| `medium` | 主题、体裁、概念、人物关系 | 人工确认 |
| `high` | 医学、法律、历史考证、家谱世系 | 专家复核 |
| `blocked` | 版权不明、敏感或不可训练内容 | 不进入训练集 |

### Step 11：生成复核队列

`review_queue.csv` 字段：

```text
item_id,item_type,source_page_id,source_chapter_id,label_or_relation,
mention_or_subject,predicate,object,evidence_text,confidence,risk_level,review_reason,reviewer_role
```

复核原因示例：

- `low_confidence`
- `high_risk_domain`
- `relation_direction_uncertain`
- `missing_evidence`
- `ambiguous_entity`
- `copyright_or_training_permission_unknown`

---

## 增强标注能力（来自与同类标注方案的对比研究）

对《张家村志》等"事件驱动型"文献的标注实践做对比后，本 Skill 在通用实体/关系之上，强制/推荐使用以下 6 项增强能力。它们都已在 `book_preannotation_schema_v1.0.json` 中以**可选字段/可选顶层数组**形式支持，向后兼容。

### 增强 A：原文摘录（最高优先级，强制）

- 每个实体与关系都必须带 `original_excerpt`：从原文截取的直接引用（含上下文窗口），而非人工概括。
- 目的：让人一眼能核对"这个标注是不是书里真的这么写的"，也是知识库/司法/学术引用的可信来源。
- 反例（不合格）：`evidence_text` 写"全书相关叙述（核心页 22）"。正例（合格）：截出"董其昌……提出山水画南北二宗论，以李思训、王维为祖"。
- 实现：抽取时对 `source_page_id`/`source_paragraph_id` 定位到的文本片段做窗口截取（前 30 字 + 命中词 + 后 60 字）。

### 增强 B：字段级置信度（推荐）

- 实体级 `confidence`（0.7/0.85/0.9）粒度太粗。拆为 `field_confidence` 对象：`{"name":0.95,"type":0.9,"page":0.85,"alias":0.7}`。
- 关系同理：`{"subject":0.9,"predicate":0.85,"object":0.9,"evidence":0.8}`。
- 用途：人工复核时优先看低分项；自动入库阈值可按字段差异化。

### 增强 C：章节级来源定位（推荐）

- `source_page_id` 仅到页（`pg_022`）。增补 `source_section_id`，精确到节，格式 `ch<NN>_sec<NN>`（如 `ch01_sec02`）。
- 来源章节字符串建议写成"第一篇·第一章""第二章·第一节"，与 `content_structure` 的 `node_id` 对应。
- 用途：把"页"升维到"章/节"，做章节级覆盖率统计与主题分析。

### 增强 D：别名/同义词体系（强制于有别名实体）

- 实体 `aliases` 数组 + 顶层 `alias_mapping` 数组（每行 `entity_id/canonical_name/alias/alias_type/source_page_id`）。
- 类型：`俗称 / 古名 / 异译 / 简称 / 别称`。例：凤栖山=大山头；神山=岑山；魏家山=松树山=岗山；通鉴=资治通鉴。
- 用途：实体消歧、跨书/跨库合并（同一座山在 A 书叫凤栖山、B 书叫大山头）。

### 增强 E：时序事件抽取（事件驱动型文献强制）

- 顶层 `events` 数组，每条事件含：`event_id / event_name / event_category / occurrence_time / time_normalized / preceding_state / resulting_state / main_entity_id / key_persons / key_organizations / original_excerpt / source_section_id / source_page_id`。
- `preceding_state → resulting_state` 表达因果与时序链，可直接生成时间线。例：`境内无人定居(唐) → 商业生产兴盛(宋) → 李氏在境内繁衍`。
- 适用：`GENEALOGY_LOCAL_GAZETTEER`、`SOCIAL_SCIENCE_HISTORY`、`LITERATURE` 及一切含"大事记/建置沿革/迁徙"的文献。
- 同时以关系 `has_preceding_state` / `has_resulting_state` / `occured_in_period` 与主实体关联。

### 增强 F：定量数据与统计抽取（含数值文献强制）

- 顶层 `quantities` 数组，每条含：`quantity_id / entity_id / metric_name / value / unit / scope / time_point / trend / attribution / original_excerpt / source_page_id`。
- 凡原文出现"数值 + 单位/比例/年份序列"的，结构化保留，而非仅当 `CONCEPT`/`NUMBER` 概念实体。例：户籍人口 1957 年底 1234 人 → 1961 年 1207 人，为 1957 年的 97.90%，人口下降（归因：三年经济困难时期）。
- 用途：方志的人口/面积/产值、科技书的指标/性能、医学书的计量值，都应落 `quantities` 而非笼统概念。

### 增强 G：最终整合总表与中文分类工作表导出（标准产物，强制）

- 把标注结果产出为 `annotation_master.xlsx` 最终整合总表：含 `目录` 概览 + `实体` 全量 + 按 `entity_type` 拆的 6 个中文分类子表（人物/地点/概念/机构/时间/作品典籍）+ `关系` + `事件` 全量 + 按 `event_category` 拆的事件分类子表 + `别名映射` + `定量数据`。所有表头用中文。
- 实体类型→中文分类 sheet 名固定映射：`PERSON→人物 / LOCATION→地点 / CONCEPT→概念 / ORGANIZATION→机构 / TIME→时间 / WORK_ARTIFACT→作品典籍`。事件按 `event_category` 实际取值各拆一表。
- 同时产出 `entity_inventory.xlsx`（全部实体 + 中文分类子表 + 关系三元组）供只看实体的人使用。
- 每表首行冻结、列宽自适应、UTF-8-BOM 防乱码；`目录` 表解释各列含义、行数与分类分布。
- 用途：一表统领全书标注，分领域 sheet 比单一 JSON 更易审阅，也是对方方案明显优于纯实体表的地方。完整表头映射、sheet 结构与生成流程见 `references/deliverable_spec.md`。

### 增强的触发建议

| 图书类型 | 必开增强 | 选开 |
|---|---|---|
| `GENEALOGY_LOCAL_GAZETTEER` | A, D, E, F | B, C, G |
| `SOCIAL_SCIENCE_HISTORY` | A, E | B, C, D, F, G |
| `TECH_ENGINEERING` / `MEDICAL` | A, F | B, C, G |
| `ART` | A, D | B, C, G |
| `TEXTBOOK` | A, G | B, C |
| `LITERATURE` | A, E | B, C, D |

---

### Step 12：生成最终整合总表（中文分类展开，强制）

基于 `book_annotation_result.json` 生成交付 Excel，这是标注任务的最后一步，也是用户最终拿到的"那一张表"：

1. 加载 schema 并做 `jsonschema` 校验，未通过不产出 Excel。
2. 生成 `annotation_master.xlsx`：`目录` 概览 + `实体` 全量 + 按 `entity_type` 拆 6 个中文分类子表（人物/地点/概念/机构/时间/作品典籍）+ `关系` + `事件` 全量 + 按 `event_category` 拆事件分类子表 + `别名映射` + `定量数据`；所有表头用中文（映射见 `references/deliverable_spec.md`），首行冻结、列宽自适应。
3. 生成 `entity_inventory.xlsx`（全部实体 + 中文分类子表 + 关系三元组）。
4. 导出 5 个独立 CSV（entity_inventory / relation_inventory / events / alias_mapping / quantities），中文表头、`utf-8-sig`。
5. 最终再跑一次 jsonschema 校验，确认 JSON 未变、Excel 可打开。

> 中文表头、分类 sheet 名映射、原文回溯、quantities 单位白名单、PDF 控制字符清洗等实现要点，统一见 `references/deliverable_spec.md`。

## 输出质量要求

最终输出必须满足：

1. 所有实体都有来源位置（`source_page_id` 至少，推荐 `source_section_id`）；
2. **所有实体与关系都带 `original_excerpt` 原文摘录**（直接引用，可回溯），`evidence_text` 不得仅写概括；
3. 所有关系都有证据文本；
4. 所有 AI 标注都有置信度（推荐 `field_confidence` 字段级）；
5. 凡有别名/异名的实体都应填充 `aliases` 并生成 `alias_mapping`；
6. 所有高风险标注进入复核队列；
7. 图书类型判断有证据；
8. 不得把无依据推断当作事实标注；
9. 输出结果要能支持后续知识库、RAG、图谱、人工标注平台导入。

---

## 已知限制与校验说明

### 1. 置信度是规则启发式分数，非模型概率

本工具链的 `confidence` 字段是基于规则的启发式分数：字典命中（0.85-0.92）、正则命中（0.90）、《》书名（0.92），按实体类型赋默认值。**它不是经过校准的模型概率**，不适合直接解释为"正确率"。它适合用于：

- 人工复核排序（优先看低分项）
- 自动入库阈值过滤（>=0.90 自动入库）
- 字段级风险定位（`field_confidence` 拆细到 name/type/page/alias）

如需校准概率，需接入 NER 模型的置信度输出或人工标注金标准做评估。

### 2. Schema 校验 ≠ 语义质量合格

`book_preannotation_schema_v1.0.json` 中 `original_excerpt` 是**可选字段**（schema 允许为空），未列入实体和关系的 `required`。因此 **SCHEMA PASS 只证明 JSON 结构合法**，不证明证据链完整。

`validate.py` 提供两级校验：
- **Level 1 Schema 校验**：结构合法性
- **Level 2 语义质量校验**：检查 `original_excerpt` 覆盖率、来源定位完整性、置信度与复核状态一致性、事件分类覆盖、别名映射完整性、复核队列覆盖

只有 Level 1 + Level 2 同时 PASS 才接近规范要求，但高风险标注仍需人工复核。

### 3. 多模态仍主要是设计接口

本工具链基于 PDF 文本提取（pdfplumber），**没有真正的图片识别、表格结构恢复或医学影像理解实现**。图表标注（`figures_tables`）的能力边界：

- ✅ 能做：基于图题、图注、正文引用的 OCR 文本生成候选标注
- ❌ 不能做：图片视觉内容识别、表格单元格结构恢复、医学影像病理特征提取
- 当只有 OCR 文本时，图表 `review_status` 必须设为 `pending`

如需多模态能力，需接入：
- 图片识别模型（如 CLIP/ViT）做图注生成与实体关联
- 表格结构恢复模型（如 TableTransformer）做单元格抽取
- 医学/艺术领域专用模型做专业标注

### 4. 图书类型分类器基于关键词信号

`annotate.py` 中的 `classify_book_type()` 读取 `taxonomy/book_types.json`，基于关键词信号命中数自动判断图书类型。这是一个简单的规则分类器，不是机器学习模型。对于：

- 领域特征明显的图书（教材、医学、法律）→ 分类准确
- 跨领域或边缘类型 → 可能误判，`review_status` 会设为 `needs_human_review`

---

## 最小可用输出结构

```json
{
  "schema_version": "book_preannotation_schema_v1.0",
  "book_type": {},
  "work": {},
  "instance": {},
  "digital_file": {},
  "pages": [],
  "content_structure": [],
  "entities": [],
  "relations": [],
  "figures_tables": [],
  "events": [],
  "alias_mapping": [],
  "quantities": [],
  "quality_control": {},
  "review_queue": []
}
```

---

## 可执行脚本工具链（scripts/）

本 Skill 提供 4 个可复用 Python 脚本，覆盖从 PDF 到最终 Excel 的完整流程。脚本是通用模板，适配新图书时只需修改字典与章节结构。

### 环境准备

```bash
# 使用隔离 venv（推荐）
python -m venv ~/.workbuddy/binaries/python/envs/default
~/.workbuddy/binaries/python/envs/default/Scripts/pip install pdfplumber openpyxl jsonschema
```

### 执行流程（4 步）

```bash
SKILL=~/.workbuddy/skills/book_preannotation_skill/scripts
PY=~/.workbuddy/binaries/python/envs/default/Scripts/python.exe

# Step 1: 提取 PDF 文本 → book_input/
$PY $SKILL/extract_pdf.py "输入.pdf" book_input/

# Step 2: 标注 → book_annotation_result.json
#   ⚠ 需先编辑 annotate.py 中的 CHAPTERS / PAGE_OFFSET / 实体字典
$PY $SKILL/annotate.py book_input/ annotation_output/

# Step 3: 生成 Excel + CSV
$PY $SKILL/build_excel.py annotation_output/book_annotation_result.json annotation_output/

# Step 4: 校验
$PY $SKILL/validate.py annotation_output/book_annotation_result.json
```

### 脚本说明

| 脚本 | 输入 | 输出 | 适配要点 |
|---|---|---|---|
| `extract_pdf.py` | PDF 文件路径 | manifest.json + full_text.txt + pages/*.json | 扫描前 12 页自动提取 ISBN/作者/出版社；不同 PDF 调整扫描范围 |
| `annotate.py` | book_input/ 目录 | book_annotation_result.json | **核心适配点**：修改 `PAGE_OFFSET`（正文第1页的物理页码）、`CHAPTERS`（章节树）、6 个实体字典 |
| `build_excel.py` | book_annotation_result.json | annotation_master.xlsx + entity_inventory.xlsx + 6 CSV | 通用，无需修改；自动处理中文表头/分类子表/非法字符清洗 |
| `validate.py` | book_annotation_result.json | 校验报告（PASS/FAIL） | 通用；自动统计实体分布与原文摘录覆盖率 |

### 适配新图书的检查清单

1. [ ] 运行 `extract_pdf.py` 提取全文，确认页数与字数合理
2. [ ] 查看目录页，确定 `PAGE_OFFSET`（正文第 1 页 = 物理页码 减去 前置页数）
3. [ ] 填写 `CHAPTERS`：每章含 node_id / title / start_log（书内页码）/ sections
4. [ ] 通读全书，扩充 6 个实体字典（PERSONS / LOCATIONS / CONCEPTS / ORGS / TIMES / KNOWN_WORKS）
5. [ ] `find_mentions` 会自动过滤字典中未在文本出现的条目，所以字典可以尽量全
6. [ ] 《》正则会自动补充字典未覆盖的作品典籍
7. [ ] 填写 RELATION_DEFS / EVENT_DEFS / QUANT_DEFS（关系/事件/定量定义）
8. [ ] 运行 `annotate.py` → `build_excel.py` → `validate.py`
9. [ ] 确认 SCHEMA PASS 且实体带 original_excerpt 覆盖率 = 100%

### 关键经验（来自《江南：中国文雅的源流》实战标注，440 实体）

1. **字典 + find_mentions 验证模式最有效**：先建大字典（人物 175+ / 地点 97+ / 概念 86+），再用 `str.find` 在逐页文本中验证，自动过滤未出现条目。比纯正则挖掘精度高、噪声低。
2. **人物挖掘正则精度低**：`XX先生/氏/公` 模式噪声极大（355 候选仅约 10% 有效）；`人名(生卒年)` 模式精度高但召回低。推荐以字典为主、正则为辅。
3. **《》正则可靠**：`《([^》\n]{1,50})》` 可稳定抽取全部书名，去重后即为作品典籍实体集。
4. **章节定位三级追溯**：`source_page_id`（页）+ `source_section_id`（节 `chNN_secNN`）+ `original_excerpt`（原文窗口 前30+命中+后60），让每个标注可回溯到"第几章第几节第几页的哪段话"。
5. **openpyxl 新版坑点**：`ILLEGAL_CHARACTERS_RE` 导入路径从 `openpyxl.utils.cell` 变为 `openpyxl.cell.cell`，必须 try/except 两个路径。
6. **CSV 编码**：必须用 `utf-8-sig`（带 BOM），否则 Excel 打开中文乱码。
7. **Excel 占用锁**：生成前确认 annotation_master.xlsx 未被 Excel 打开，否则 `PermissionError`。
