# -*- coding: utf-8 -*-
"""
Step 3: Excel/CSV 生成脚本（通用）

用法：
  python build_excel.py <book_annotation_result.json> <输出目录>

读取主标注 JSON，生成：
  - annotation_master.xlsx  （最终整合总表，17 sheet 中文表头）
  - entity_inventory.xlsx   （实体分类分表）
  - entity_inventory.csv / relation_inventory.csv / events.csv
  - alias_mapping.csv / quantities.csv / review_queue.csv

依赖：openpyxl

关键坑点：
  1. openpyxl 新版（>=3.1）ILLEGAL_CHARACTERS_RE 导入路径变了：
     旧：from openpyxl.utils.cell import ILLEGAL_CHARACTERS_RE  ← 会 ImportError
     新：from openpyxl.cell.cell import ILLEGAL_CHARACTERS_RE
     建议：try/except 两个路径都试
  2. CSV 用 utf-8-sig 编码（带 BOM），否则 Excel 打开中文乱码
  3. Sheet 名不能含 : / ? * [ ] 且 <= 31 字符，需清洗
  4. 首行冻结 ws.freeze_panes = "A2"（冻结第1行，注意不是 "A1"——"A1" 不冻结任何行）
  5. 列宽自适应：遍历前 200 行取最大长度
  6. 事件分类 sheet 应按数据中实际出现的 event_category 动态生成，不要硬编码分类列表
"""
import os, sys, json, csv, re
from collections import Counter
from openpyxl import Workbook
from openpyxl.utils import get_column_letter

# openpyxl 版本兼容导入
try:
    from openpyxl.utils.cell import ILLEGAL_CHARACTERS_RE
except ImportError:
    from openpyxl.cell.cell import ILLEGAL_CHARACTERS_RE

# ===== 中文表头映射（权威，勿改） =====
ENTITY_HEADERS = ["标注ID","实体ID","实体类型","提及文本","规范名称","分类","置信度","来源章节","来源页码","出现频次","别名","字段级置信度","原文摘录","复核状态"]
ENTITY_KEYS = ["annotation_id","entity_id","entity_type","mention_text","canonical_name","category","confidence","source_section_id","source_page_id","frequency","aliases","field_confidence","original_excerpt","review_status"]
ENTITY_TYPE_CN = {"PERSON":"人物","LOCATION":"地点","CONCEPT":"概念","ORGANIZATION":"机构","TIME":"时间","WORK_ARTIFACT":"作品典籍"}

RELATION_HEADERS = ["关系ID","主体实体ID","关系谓词","客体实体ID","主体提及","客体提及","置信度","来源页码","原文摘录","字段级置信度","复核状态"]
RELATION_KEYS = ["relation_id","subject_entity_id","predicate","object_entity_id","subject_mention_text","object_mention_text","confidence","source_page_id","original_excerpt","field_confidence","review_status"]

EVENT_HEADERS = ["事件ID","事件名称","事件分类","发生时间","归一化时间","前序状态","结果状态","主体实体ID","原文摘录","来源章节","来源页码","置信度","复核状态"]
EVENT_KEYS = ["event_id","event_name","event_category","occurrence_time","time_normalized","preceding_state","resulting_state","main_entity_id","original_excerpt","source_chapter_id","source_page_id","confidence","review_status"]

ALIAS_HEADERS = ["实体ID","规范名称","别名","别名类型","来源页码"]
ALIAS_KEYS = ["entity_id","canonical_name","alias","alias_type","source_page_id"]

QUANT_HEADERS = ["定量ID","实体ID","指标名称","数值","单位","统计口径","时间点","变动趋势","归因","原文摘录","来源页码","置信度"]
QUANT_KEYS = ["quantity_id","entity_id","metric_name","value","unit","scope","time_point","trend","attribution","original_excerpt","source_page_id","confidence"]

RQ_HEADERS = ["项目ID","项目类型","来源页码","来源章节","标签或关系","主体提及","谓词","客体","证据文本","置信度","风险等级","复核原因","复核角色"]
RQ_KEYS = ["item_id","item_type","source_page_id","source_chapter_id","label_or_relation","mention_or_subject","predicate","object","evidence_text","confidence","risk_level","review_reason","reviewer_role"]

def clean(s):
    if s is None: return None
    if not isinstance(s, str): s = str(s)
    return ILLEGAL_CHARACTERS_RE.sub("", s)

def safe_sheet_name(name):
    return re.sub(r"[:\/\\\?\*\[\]]", "_", str(name))[:31]

def fmt_val(v):
    if v is None: return ""
    if isinstance(v, list): return "、".join(str(x) for x in v)
    if isinstance(v, dict): return json.dumps(v, ensure_ascii=False)
    return str(v)

def row_from(item, keys):
    return [clean(fmt_val(item.get(k))) for k in keys]

def write_csv(path, headers, items, keys):
    with open(path, "w", encoding="utf-8-sig", newline="") as f:
        w = csv.writer(f)
        w.writerow(headers)
        for it in items:
            w.writerow(row_from(it, keys))

def add_sheet(wb, name, headers, items, keys):
    ws = wb.create_sheet(title=safe_sheet_name(name))
    ws.append([clean(h) for h in headers])
    for it in items:
        ws.append(row_from(it, keys))
    ws.freeze_panes = "A2"  # 冻结首行（A2 = 从第2行开始可滚动，第1行固定）
    for col_idx in range(1, len(headers)+1):
        max_len = len(str(headers[col_idx-1]))
        for row in ws.iter_rows(min_col=col_idx, max_col=col_idx, min_row=2, max_row=min(ws.max_row, 200)):
            for cell in row:
                if cell.value:
                    max_len = max(max_len, min(len(str(cell.value)), 60))
        ws.column_dimensions[get_column_letter(col_idx)].width = min(max_len + 4, 70)
    return ws

def build(json_path, out_dir):
    with open(json_path, "r", encoding="utf-8") as f:
        data = json.load(f)
    entities = data["entities"]
    relations = data["relations"]
    events = data["events"]
    aliases = data.get("alias_mapping", [])
    quantities = data.get("quantities", [])

    # 给实体加中文类型
    for e in entities:
        e["_etype_cn"] = ENTITY_TYPE_CN.get(e["entity_type"], e["entity_type"])

    # CSV
    write_csv(os.path.join(out_dir,"entity_inventory.csv"),
        ["标注ID","实体ID","实体类型","提及文本","规范名称","分类","置信度","来源章节","来源页码","出现频次","别名","原文摘录","复核状态"],
        entities, ["annotation_id","entity_id","_etype_cn","mention_text","canonical_name","category","confidence","source_section_id","source_page_id","frequency","aliases","original_excerpt","review_status"])
    write_csv(os.path.join(out_dir,"relation_inventory.csv"), RELATION_HEADERS, relations, RELATION_KEYS)
    write_csv(os.path.join(out_dir,"events.csv"), EVENT_HEADERS, events, EVENT_KEYS)
    write_csv(os.path.join(out_dir,"alias_mapping.csv"), ALIAS_HEADERS, aliases, ALIAS_KEYS)
    write_csv(os.path.join(out_dir,"quantities.csv"), QUANT_HEADERS, quantities, QUANT_KEYS)
    write_csv(os.path.join(out_dir,"review_queue.csv"), RQ_HEADERS, data.get("review_queue",[]), RQ_KEYS)

    # annotation_master.xlsx
    wb = Workbook(); wb.remove(wb.active)
    # 目录 sheet
    ws_toc = wb.create_sheet(title="目录")
    etype_dist = Counter(e["entity_type"] for e in entities)
    ecat_dist = Counter(e.get("event_category") for e in events if e.get("event_category"))
    toc = [["项目","值"],["Schema版本",data["schema_version"]],["实体总数",len(entities)],
           ["关系总数",len(relations)],["事件总数",len(events)],["别名总数",len(aliases)],
           ["定量总数",len(quantities)],["复核队列",len(data.get("review_queue",[]))],["",""],["实体分类分布",""]]
    for t,c in etype_dist.most_common(): toc.append([f"  {ENTITY_TYPE_CN.get(t,t)}", c])
    toc += [["",""],["事件分类分布",""]]
    for t,c in ecat_dist.most_common(): toc.append([f"  {t}", c])
    for r in toc: ws_toc.append([clean(x) for x in r])
    ws_toc.freeze_panes = "A2"; ws_toc.column_dimensions["A"].width = 28

    add_sheet(wb, "实体", ENTITY_HEADERS, entities, ENTITY_KEYS)
    for etype, cn in [("PERSON","人物"),("LOCATION","地点"),("CONCEPT","概念"),("ORGANIZATION","机构"),("TIME","时间"),("WORK_ARTIFACT","作品典籍")]:
        for e in entities:
            if e["entity_type"] == etype: e["_etype_cn"] = cn
        add_sheet(wb, cn, ENTITY_HEADERS, [e for e in entities if e["entity_type"]==etype], ENTITY_KEYS)
    add_sheet(wb, "关系", RELATION_HEADERS, relations, RELATION_KEYS)
    add_sheet(wb, "事件", EVENT_HEADERS, events, EVENT_KEYS)
    # 事件分类子表：按数据中实际出现的 event_category 动态生成（不硬编码分类列表）
    event_categories = sorted(set(e.get("event_category") for e in events if e.get("event_category")))
    for cat in event_categories:
        add_sheet(wb, cat, EVENT_HEADERS, [e for e in events if e.get("event_category")==cat], EVENT_KEYS)
    add_sheet(wb, "别名映射", ALIAS_HEADERS, aliases, ALIAS_KEYS)
    add_sheet(wb, "定量数据", QUANT_HEADERS, quantities, QUANT_KEYS)
    wb.save(os.path.join(out_dir, "annotation_master.xlsx"))

    # entity_inventory.xlsx
    wb2 = Workbook(); wb2.remove(wb2.active)
    add_sheet(wb2, "全部实体", ["标注ID","实体ID","实体类型","提及文本","规范名称","分类","置信度","来源章节","来源页码","出现频次","别名","原文摘录","复核状态"],
        entities, ["annotation_id","entity_id","_etype_cn","mention_text","canonical_name","category","confidence","source_section_id","source_page_id","frequency","aliases","original_excerpt","review_status"])
    for etype, cn in [("PERSON","人物"),("LOCATION","地点"),("CONCEPT","概念"),("ORGANIZATION","机构"),("TIME","时间"),("WORK_ARTIFACT","作品典籍")]:
        add_sheet(wb2, cn, ["标注ID","实体ID","实体类型","提及文本","规范名称","分类","置信度","来源章节","来源页码","出现频次","别名","原文摘录","复核状态"],
            [e for e in entities if e["entity_type"]==etype], ["annotation_id","entity_id","_etype_cn","mention_text","canonical_name","category","confidence","source_section_id","source_page_id","frequency","aliases","original_excerpt","review_status"])
    add_sheet(wb2, "关系三元组", RELATION_HEADERS, relations, RELATION_KEYS)
    wb2.save(os.path.join(out_dir, "entity_inventory.xlsx"))

    print(f"Done: annotation_master.xlsx + entity_inventory.xlsx + 6 CSV -> {out_dir}")

if __name__ == "__main__":
    if len(sys.argv) < 3:
        print("Usage: python build_excel.py <book_annotation_result.json> <输出目录>")
        sys.exit(1)
    build(sys.argv[1], sys.argv[2])
