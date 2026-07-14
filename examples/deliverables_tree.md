# 最终产物树示例（以《江南：中国文雅的源流》为例）

下面是按 `references/deliverable_spec.md` 规范产出的真实目录与 sheet 结构，供执行标注时对照。

> 以下数据来自 2026-07-13 使用 `scripts/` 工具链对该书的实际标注（pdfplumber 提取 + 字典+正则标注 + openpyxl 生成 Excel），jsonschema 校验 PASS。

## 目录树

```text
annotation_output/
├── book_annotation_result.json      # 主标注源（440 实体 / 49 关系 / 25 事件 / 212 别名 / 12 定量，jsonschema PASS）
├── annotation_master.xlsx           # 【最终整合总表】17 sheet，中文表头
├── entity_inventory.xlsx            # 实体分类分表
├── book_type_report.md              # 图书类型判断报告
├── annotation_summary.md            # 标注总结报告
├── review_queue.csv                 # 318 项复核队列
├── entity_inventory.csv             # 440 行，中文表头，utf-8-sig
├── relation_inventory.csv           # 49 行，中文表头
├── events.csv                       # 25 行，中文表头
├── alias_mapping.csv                # 212 行，中文表头
└── quantities.csv                   # 12 行，中文表头
```

## annotation_master.xlsx 的 sheet 与行数（实拍）

| Sheet | 行数 | 说明 |
|---|---|---|
| 目录 | 16 | 概览 + 实体/事件分类分布 |
| 实体 | 440 | 全部实体（含 original_excerpt / field_confidence / source_section_id / frequency / aliases） |
| 人物 | 123 | PERSON |
| 地点 | 82 | LOCATION |
| 概念 | 69 | CONCEPT |
| 机构 | 24 | ORGANIZATION |
| 时间 | 44 | TIME |
| 作品典籍 | 98 | WORK_ARTIFACT（字典 51 + 《》正则 47） |
| 关系 | 49 | 关系三元组（含原文摘录、字段级置信度） |
| 事件 | 25 | 全部时序事件（含 preceding/resulting_state） |
| 政治军事 | 10 | event_category=政治军事 |
| 文化出版 | 8 | event_category=文化出版 |
| 对外交流 | 3 | event_category=对外交流 |
| 制度科举 | 3 | event_category=制度科举 |
| 其他 | 1 | event_category=其他 |
| 别名映射 | 212 | 别名/同义词 |
| 定量数据 | 12 | 高置信定量 |

> 实体分类分布合计 123+82+69+24+44+98 = 440，与「实体」全量表一致；事件分类分布合计 10+8+3+3+1 = 25，与「事件」全量表一致。所有实体/关系/事件/定量 100% 带 original_excerpt 原文摘录。

## 执行命令（直接复用）

```bash
SKILL=~/.workbuddy/skills/book_preannotation_skill/scripts
PY=~/.workbuddy/binaries/python/envs/default/Scripts/python.exe

# Step 1: 提取 PDF
$PY $SKILL/extract_pdf.py "江南.pdf" book_input/

# Step 2: 标注（需先编辑 annotate.py 填入字典与章节结构）
$PY $SKILL/annotate.py book_input/ annotation_output/

# Step 3: 生成 Excel + CSV
$PY $SKILL/build_excel.py annotation_output/book_annotation_result.json annotation_output/

# Step 4: 校验
$PY $SKILL/validate.py annotation_output/book_annotation_result.json
```
