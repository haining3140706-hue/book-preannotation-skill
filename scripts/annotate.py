# -*- coding: utf-8 -*-
"""
Step 2: 标注主脚本（通用模板）

用法：
  python annotate.py <book_input目录> <annotation_output目录>

核心逻辑：
  1. 加载 pages/*.json + full_text.txt
  2. 定义章节结构（需按目标图书目录修改 CHAPTERS）
  3. 定义实体字典 PERSONS/LOCATIONS/CONCEPTS/ORGS/TIMES/KNOWN_WORKS（需按目标图书扩充）
  4. find_mentions 验证：只在全文实际出现的实体才标注（自动过滤字典中未出现的条目）
  5. 《》正则补充抽取作品典籍
  6. 定义关系/事件/别名/定量（需按目标图书内容填写）
  7. 生成 book_annotation_result.json

适配要点：
  - CHAPTERS：根据图书目录页解析，章节起始页 = 书内逻辑页码；物理页 = 逻辑页 + 偏移量
  - PAGE_OFFSET：正文第 1 页对应的物理页码（版权页/自序/目录等前置页数 + 1）
  - 字典扩充：通读全书后，把人物/地点/概念/机构/作品/时间填入对应列表
  - find_mentions 会自动跳过未在文本中出现的字典条目，所以字典可以尽量全
"""
import os, sys, json, re, glob
from collections import Counter

def load_pages(book_input_dir):
    pages_dir = os.path.join(book_input_dir, "pages")
    page_files = sorted(glob.glob(os.path.join(pages_dir, "page_*.json")))
    pages = []
    for pf in page_files:
        with open(pf, "r", encoding="utf-8") as f:
            pages.append(json.load(f))
    page_text_map = {p["page_no_physical"]: (p.get("text") or "") for p in pages}
    full_text = "\n\n".join(f"===== PAGE {p['page_no_physical']} =====\n{page_text_map[p['page_no_physical']]}" for p in pages)
    return pages, page_text_map, full_text

# ===== 章节结构模板（需按目标图书修改） =====
# PAGE_OFFSET = 正文第1页（书内页码1）对应的物理PDF页码
# 例如：封面1页 + 版权页1页 + 自序4页 + 目录5页 + 空白2页 = 13，则 PAGE_OFFSET = 14
PAGE_OFFSET = 14

def logical_to_physical(lp):
    return lp + PAGE_OFFSET - 1

def make_chapters():
    """返回章节列表，每章含 node_id/title/start_log/end_log/sections"""
    # 按目标图书目录修改此处
    return [
        {"node_id":"ch00","title":"序章","start_log":1,"end_log":25,"sections":[
            {"node_id":"ch00_sec01","title":"第一节","start_log":1}]},
        # ... 更多章节
    ]

def page_to_section(physical_page, chapters, log_to_sec):
    log = physical_page - PAGE_OFFSET + 1
    if log < 1:
        return ("front","front","前置","前置")
    s = log_to_sec.get(log)
    if s: return s
    for ch in chapters:
        if ch["start_log"] <= log <= ch.get("end_log", ch["start_log"]+5):
            last = ch["sections"][0] if ch["sections"] else None
            for s2 in ch["sections"]:
                if s2["start_log"] <= log: last = s2
                else: break
            if last: return (ch["node_id"], last["node_id"], ch["title"], last["title"])
    return ("back","back","后置","后置")

# ===== 实体抽取核心函数 =====
def find_mentions(name, page_text_map):
    """在逐页文本中查找 name 的所有出现，返回 [(page_no, offset, excerpt), ...]"""
    results = []
    for pn, ptxt in page_text_map.items():
        if not ptxt: continue
        start = 0
        while True:
            idx = ptxt.find(name, start)
            if idx == -1: break
            ctx_start = max(0, idx - 30)
            ctx_end = min(len(ptxt), idx + len(name) + 60)
            excerpt = re.sub(r"\s+", " ", ptxt[ctx_start:ctx_end].replace("\n"," ").strip())
            results.append((pn, idx, excerpt))
            start = idx + len(name)
    return results

# ===== 主流程 =====
def annotate(book_input_dir, out_dir):
    pages, page_text_map, full_text = load_pages(book_input_dir)
    chapters = make_chapters()

    # 构建 逻辑页->章节 映射
    log_to_sec = {}
    for ch in chapters:
        for i, sec in enumerate(ch["sections"]):
            end = ch["sections"][i+1]["start_log"]-1 if i+1 < len(ch["sections"]) else ch.get("end_log", sec["start_log"]+5)
            for lg in range(sec["start_log"], end+1):
                log_to_sec[lg] = (ch["node_id"], sec["node_id"], ch["title"], sec["title"])

    entities = []
    entity_first_seen = {}

    def add_entity(mention, canonical, etype, meta, page_no, offset, excerpt, section_info, freq):
        key = (canonical, etype)
        if key in entity_first_seen: return entity_first_seen[key]
        eid = f"ent_{len(entities)+1:06d}"
        ch_id, sec_id, ch_title, sec_title = section_info
        conf = meta.get("confidence", 0.85)
        risk = meta.get("risk", "medium")
        if etype == "WORK_ARTIFACT": conf = max(conf, 0.92); risk = "low"
        elif etype == "LOCATION": conf = max(conf, 0.88); risk = "low"
        elif etype == "TIME": conf = max(conf, 0.90); risk = "low"
        elif etype == "ORGANIZATION": conf = max(conf, 0.88); risk = "low"
        elif etype == "PERSON": conf = max(conf, 0.85); risk = "medium"
        elif etype == "CONCEPT": conf = max(conf, 0.80); risk = "medium"
        review = "auto_accepted" if conf >= 0.90 else ("pending" if conf >= 0.75 else "needs_human_review")
        ent = {
            "annotation_id": f"ann_{len(entities)+1:06d}", "entity_id": eid, "entity_type": etype,
            "mention_text": mention, "canonical_name": canonical, "normalized_value": meta.get("normalized"),
            "external_id": None, "source_work_id": "work_000001", "source_instance_id": "instance_000001",
            "source_file_id": "file_000001", "source_page_id": f"pg_{page_no:03d}",
            "source_chapter_id": sec_id, "source_paragraph_id": None,
            "start_offset": offset, "end_offset": offset+len(mention), "bbox": None,
            "evidence_text": excerpt, "annotation_source": "AI_rule_based", "confidence": conf,
            "risk_level": risk, "review_status": review, "category": meta.get("category"),
            "aliases": meta.get("alias"), "original_excerpt": excerpt,
            "field_confidence": {"name": conf, "type": conf-0.05, "page": conf-0.05, "alias": 0.7},
            "source_section_id": sec_id, "frequency": freq,
        }
        entities.append(ent)
        entity_first_seen[key] = eid
        return eid

    def extract_from_dict(items, etype):
        added = 0
        for mention, canonical, meta in items:
            mentions = find_mentions(canonical, page_text_map)
            if not mentions: mentions = find_mentions(mention, page_text_map)
            if not mentions: continue
            first = mentions[0]
            sec = page_to_section(first[0], chapters, log_to_sec)
            add_entity(mention, canonical, etype, meta, first[0], first[1], first[2], sec, len(mentions))
            added += 1
        print(f"  {etype}: {added} added")

    # ===== 实体字典（需按目标图书扩充） =====
    PERSONS = [
        # ("提及文本","规范名称",{"alias":["别名"],"years":"生卒年","role":"身份","category":"人物"}),
    ]
    LOCATIONS = []
    CONCEPTS = []
    ORGS = []
    TIMES = []
    KNOWN_WORKS = [
        # ("《书名》","书名",{"author":"作者","alias":["简称"],"category":"作品典籍"}),
    ]

    print("Extracting entities...")
    extract_from_dict(PERSONS, "PERSON")
    extract_from_dict(LOCATIONS, "LOCATION")
    extract_from_dict(CONCEPTS, "CONCEPT")
    extract_from_dict(ORGS, "ORGANIZATION")
    extract_from_dict(TIMES, "TIME")
    extract_from_dict(KNOWN_WORKS, "WORK_ARTIFACT")

    # 《》正则补充
    known_titles = set()
    for _, c, _ in KNOWN_WORKS:
        known_titles.add(c); known_titles.add(c.strip("《》"))
    seen = set()
    for pn in sorted(page_text_map.keys()):
        ptxt = page_text_map[pn]
        if not ptxt: continue
        for m in re.finditer(r"《([^》\n]{1,50})》", ptxt):
            t = m.group(1).strip()
            if not t or t in known_titles or t in seen: continue
            seen.add(t)
            excerpt = re.sub(r"\s+", " ", ptxt[max(0,m.start()-30):m.end()+60].replace("\n"," ").strip())
            sec = page_to_section(pn, chapters, log_to_sec)
            add_entity("《"+t+"》", t, "WORK_ARTIFACT", {"category":"作品典籍","confidence":0.90}, pn, m.start(), excerpt, sec, 1)

    print(f"Total entities: {len(entities)}")

    # ===== 以下为关系/事件/别名/定量/复核队列/主JSON 的构建 =====
    # 详见完整示例 scripts/annotate_full_example.py
    # 此处省略，结构同 book_preannotation_schema_v1.0.json

    return entities

if __name__ == "__main__":
    if len(sys.argv) < 3:
        print("Usage: python annotate.py <book_input目录> <annotation_output目录>")
        sys.exit(1)
    ents = annotate(sys.argv[1], sys.argv[2])
    print(f"Result: {len(ents)} entities")
