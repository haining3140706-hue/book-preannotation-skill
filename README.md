# Book Preannotation Skill

这是一个用于图书冷启动 AI 预标注的 Codex Skill 包。

## 包含文件

- `SKILL.md`：主技能说明，Codex 优先阅读。
- `schema/book_preannotation_schema_v1.0.json`：标注结果 JSON Schema（含 `events` / `alias_mapping` / `quantities` 可选顶层数组与实体/关系增强字段）。
- `taxonomy/book_types.json`：图书类型判断标签与触发特征。
- `taxonomy/label_sets.json`：基础标签、关系标签、领域扩展包（含 `social_science_history` / `literature` 等）。
- `prompts/annotation_system_prompt.md`：可直接作为系统提示词使用（已含原文摘录、字段级置信度、事件/定量抽取等强制规则）。
- `examples/input_manifest.json`：输入样例。
- `examples/output_example.json`：输出样例（含 `original_excerpt` / `aliases` / `field_confidence` / `events` / `alias_mapping` / `quantities`）。
- `output_templates/review_queue_header.csv`：复核队列表头。
- `references/best_practices.md`：与事件驱动型标注方案（以《张家村志》为例）的对比研究与落地指南。
- `references/deliverable_spec.md`：最终交付物规范（中文分类展开的整合总表结构、中文表头映射、生成流程与坑点）。
- `examples/deliverables_tree.md`：最终产物目录树与 sheet 行数示例（以《江南：中国文雅的源流》为例）。

## 核心能力

1. 图书类型判断 + 领域扩展包加载；
2. 书目对象（Work/Instance/DigitalFile）；
3. 页面 / 版面 / 章节 / 段落结构；
4. 通用实体 + 关系三元组，**强制 `original_excerpt` 原文摘录**；
5. **别名/同义词体系**（`aliases` + `alias_mapping`）；
6. **章节级来源定位**（`source_section_id` 配合 `source_page_id`）；
7. **字段级置信度**（`field_confidence`）；
8. **时序事件抽取**（`events`：`preceding_state → resulting_state`）；
9. **定量数据与统计抽取**（`quantities`：数值 + 单位 + 趋势 + 归因）；
10. 图表 / 多模态对象标注；
11. 最终整合总表 `annotation_master.xlsx`（中文表头、实体按 人物/地点/概念/机构/时间/作品典籍 展开、事件按 `event_category` 展开）+ `entity_inventory.xlsx` 中文分类分表；
12. 人工复核队列。

## 使用方式

将本文件夹放入 Codex 可访问的技能目录中。执行任务时，让 Codex 读取 `SKILL.md`，并将待处理图书的 OCR 文本、页面结构或文件解析结果放入 `book_input/`。

推荐指令：

```text
请使用 book_preannotation_skill 对 book_input/ 中的这本书进行完整预标注，最终产物必须是 annotation_master.xlsx 整合总表（中文表头、实体按 人物/地点/概念/机构/时间/作品典籍 展开、事件按 event_category 展开），并同步输出 entity_inventory.xlsx 与 5 个中文表头 CSV。所有实体/关系带 original_excerpt 原文摘录，事件驱动或含定量数据的内容分别落 events / quantities 数组。
```
