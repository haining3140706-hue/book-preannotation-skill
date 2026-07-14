# 最佳实践参考：事件驱动型标注（来自《张家村志》方案对比）

本文件记录一次与同类图书标注方案的对比研究，并给出在本 Skill 中落地的具体做法。
对比对象：某公司对《张家村志》（方志/村志类）的结构化标注结果（9+ 个领域 sheet：地理与自然资源 / 历史沿革·村落变迁 / 人口与家族 / 经济与产业 / 人物与荣誉 / 基础设施与公共服务 / 文化风俗 / 政治与组织 …）。

---

## 一、两套方案的根本差异

| 维度 | 对方（张家村志） | 本 Skill 原方案（江南文雅的源流） |
|---|---|---|
| 核心模型 | **事件驱动**（Event-centric） | **实体驱动**（Entity-centric） |
| 最小单元 | 一条事件记录 = 名称+类别+时间+前序状态→结果 | 一个实体 = ID+类型+名+属性+出处 |
| 关系表达 | 隐含在事件的 `前序状态 → 结果` 字段（因果链） | 显式关系三元组表（主语-谓语-宾语） |
| Schema 策略 | **领域分表**（每 sheet 不同列结构） | **通用 Schema**（6 类统一字段，合并数组） |

结论：对方擅长**时间序列/定量分析/地理坐标/别名体系**；本 Skill 擅长**大规模自动挖掘/三层空间锚定/标准化校验/多格式输出**。二者互补。

---

## 二、对方明显优于我们的 6 点（已在本 Skill 落地）

### 1. 原文证据链（最大差距 → 已强制为 `original_excerpt`）
对方每一行都带「文献摘录」字段，直接引用原文。本 Skill 原先 `evidence_text` 常写"全书相关叙述（核心页 22）"这类概括，无原文。
- 落地：实体与关系都强制 `original_excerpt`（建议窗口 40–120 字：前 30 + 命中词 + 后 60）。

### 2. 字段级置信度（→ `field_confidence`）
对方 PPT 展示了逐字段置信度：`时间:1730→类型:年份→置信度:高`。
- 落地：实体 `confidence` 拆为 `field_confidence: {"name":0.95,"type":0.9,"page":0.85}`；关系同理。

### 3. 章节级来源定位（→ `source_section_id`）
对方来源是"第一篇·第一章""第二章·第一节"，精确到节；本 Skill 原仅 `pg_022`（页级）。
- 落地：新增 `source_section_id`（格式 `ch<NN>_sec<NN>`），与 `content_structure.node_id` 对应。

### 4. 别名/同义词体系（→ `aliases` + `alias_mapping`）
对方地理表有「别名」列：凤栖山=大山头；神山=岑山；魏家山=松树山=岗山。
- 落地：实体 `aliases` 数组 + 顶层 `alias_mapping` 数组（含 `alias_type`）。

### 5. 时序因果建模（→ `events`：`preceding_state → resulting_state`）
对方事件表有 `前序状态 → 结果` 双字段，可直接画时间线。
- 落地：新增顶层 `events` 数组，字段含 `occurrence_time / time_normalized / preceding_state / resulting_state / key_persons / key_organizations`。

### 6. 定量数据的专门处理（→ `quantities`）
对方有独立统计 sheet，含：数值+单位、变动趋势（"为1957年的97.90%，人口下降"）、制度归因（"三年经济困难时期"）。
- 落地：新增顶层 `quantities` 数组，字段含 `metric_name / value / unit / scope / time_point / trend / attribution`。

---

## 三、我们优于对方的点（保留，不退化）

1. **大规模自动挖掘**：正则从全文批量挖实体（如 453 个《》书名），对方数据量小、偏人工。
2. **三层空间锚定**：页节点 + 段落 region + 实体嵌套；对方主要是事件行，缺逐页/逐段中间层。
3. **Schema 校验与标准化**：JSON Schema Draft 自动校验，字段命名规范；对方是自由格式 Excel。
4. **多格式输出**：JSON（程序可用）+ Excel + CSV 并行；对方只有 Excel。

---

## 四、落地检查清单（执行标注任务时逐条核对）

- [ ] 每个实体/关系都写了 `original_excerpt`（原文直接引用，可回溯）？
- [ ] 有别名/异名的实体填了 `aliases`，并生成 `alias_mapping`？
- [ ] 定位同时给了 `source_section_id`（chXX_secYY）与 `source_page_id`？
- [ ] 实体/关系提供了 `field_confidence`（至少实体级 `confidence` 已拆细）？
- [ ] 事件驱动型文献抽了 `events`（含 preceding/resulting_state）？
- [ ] 含数值+单位的内容抽了 `quantities`（而非仅当概念）？
- [ ] 最终产物是 `annotation_master.xlsx` 整合总表（中文表头、实体按 人物/地点/概念/机构/时间/作品典籍 展开、事件按 `event_category` 展开）+ `entity_inventory.xlsx` 中文分表 + 5 个中文表头 CSV（entity_inventory/relation_inventory/events/alias_mapping/quantities）？

---

## 五、示例对比（同一段原文）

**原文（张家村志·建置沿革）**：
> 清雍正八年（1730），属永安里。民国三十年（1941），属永宁区。1984年，改为张家村。

**对方结构化记录（维度：建置沿革）**：
| 时间 | 行政归属 | 结果 | 置信度 |
|---|---|---|---|
| 1730 | 永安县(组织) | — | 高 |
| 1941 | 永宁区(组织) | — | 高 |
| 1984 | — | 改为张家村(事件) | 高 |

**本 Skill 对应输出（events + relations）**：
```json
{
  "events": [{
    "event_id": "evt_0001",
    "event_name": "建置归属变更",
    "event_category": "行政隶属",
    "occurrence_time": "清雍正八年（1730）",
    "time_normalized": "1730",
    "preceding_state": "未明确归属",
    "resulting_state": "属永安里",
    "original_excerpt": "清雍正八年（1730），属永安里。",
    "source_section_id": "ch02_sec01",
    "source_page_id": "pg_045",
    "confidence": 0.95,
    "review_status": "auto_accepted"
  }],
  "alias_mapping": [
    {"entity_id":"loc_0001","canonical_name":"张家村","alias":"张家村域","alias_type":"别称"}
  ]
}
```

---

## 六、对 Schema 与 Taxonomy 的改动摘要（v1.0 向后兼容）

- Schema 顶层新增可选数组：`events` / `alias_mapping` / `quantities`（原有 `required` 列表不变，旧输出仍合法）。
- `entities` 新增可选字段：`aliases` / `original_excerpt` / `field_confidence` / `source_section_id` / `category` / `frequency`。
- `relations` 新增可选字段：`original_excerpt` / `field_confidence`。
- Taxonomy 新增基础类型：`QUANTITY` / `STATISTIC` / `ALIAS`；新增关系：`has_alias` / `has_quantity` / `has_preceding_state` / `has_resulting_state` / `occured_in_period` / `extracted_from`。
- 补齐 `book_types.json` 已引用但缺失的扩展包：`social_science_history` 与 `literature`。
