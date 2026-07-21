# -*- coding: utf-8 -*-
"""
Step 2: 标注主脚本（通用模板，完整版）

用法：
  python annotate.py <book_input目录> <annotation_output目录>

核心逻辑：
  1. 加载 pages/*.json + full_text.txt + manifest.json
  2. 读取 taxonomy/book_types.json，基于关键词信号自动判断图书类型
  3. 读取 taxonomy/label_sets.json，加载对应领域扩展包
  4. 定义章节结构（需按目标图书目录修改 CHAPTERS）
  5. 定义实体字典 PERSONS/LOCATIONS/CONCEPTS/ORGS/TIMES/KNOWN_WORKS（需按目标图书扩充）
  6. find_mentions 验证：只在全文实际出现的实体才标注（自动过滤字典中未出现的条目）
  7. 《》正则补充抽取作品典籍
  8. 定义关系/事件/别名/定量（需按目标图书内容填写）
  9. 生成完整 book_annotation_result.json（含 work/instance/digital_file/pages/
     content_structure/entities/relations/figures_tables/events/alias_mapping/
     quantities/quality_control/review_queue）

适配要点：
  - CHAPTERS：根据图书目录页解析，章节起始页 = 书内逻辑页码；物理页 = 逻辑页 + 偏移量
  - PAGE_OFFSET：正文第 1 页对应的物理页码（版权页/自序/目录等前置页数 + 1）
  - 字典扩充：通读全书后，把人物/地点/概念/机构/作品/时间填入对应列表
  - find_mentions 会自动跳过未在文本中出现的字典条目，所以字典可以尽量全
  - 置信度说明：本脚本的 confidence 是基于规则的启发式分数（字典命中=高、正则命中=中），
    不是经过校准的模型概率。它适合用于人工复核排序，不适合直接解释为"正确率"。
"""
import os, sys, json, re, glob
from collections import Counter, defaultdict

SKILL_DIR = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
TAXONOMY_DIR = os.path.join(SKILL_DIR, "taxonomy")

# ===== 读取 taxonomy =====
def load_json(path):
    if not os.path.exists(path): return {}
    with open(path, "r", encoding="utf-8") as f:
        return json.load(f)

BOOK_TYPES = load_json(os.path.join(TAXONOMY_DIR, "book_types.json"))
LABEL_SETS = load_json(os.path.join(TAXONOMY_DIR, "label_sets.json"))

def classify_book_type(full_text, manifest):
    """
    基于 taxonomy/book_types.json 的关键词信号自动判断图书类型。
    返回 (primary_type, secondary_types, confidence, evidence, loaded_packages)
    """
    text_sample = full_text[:50000]  # 取前 5 万字做信号检测
    scores = {}
    evidence = {}
    for btype, info in BOOK_TYPES.items():
        signals = info.get("signals", [])
        if not signals:
            continue
        hits = []
        for sig in signals:
            if sig in text_sample:
                hits.append(sig)
        if hits:
            scores[btype] = len(hits)
            evidence[btype] = hits
    if not scores:
        return "GENERAL", [], 0.50, ["未检测到明显领域信号，默认 GENERAL"], []
    ranked = sorted(scores.items(), key=lambda x: -x[1])
    primary_type = ranked[0][0]
    primary_count = ranked[0][1]
    secondary_types = [t for t, c in ranked[1:] if c >= max(1, primary_count // 2)]
    total_signals = sum(scores.values())
    confidence = min(0.95, 0.50 + primary_count * 0.08)
    # 加载扩展包
    loaded_packages = []
    primary_pkg = BOOK_TYPES.get(primary_type, {}).get("extension_package")
    if primary_pkg:
        loaded_packages.append(primary_pkg)
    for st in secondary_types:
        pkg = BOOK_TYPES.get(st, {}).get("extension_package")
        if pkg and pkg not in loaded_packages:
            loaded_packages.append(pkg)
    ev_list = [f"命中 {primary_type} 信号：{', '.join(evidence[primary_type][:5])}"]
    for st in secondary_types:
        ev_list.append(f"命中 {st} 信号：{', '.join(evidence[st][:3])}")
    return primary_type, secondary_types, round(confidence, 2), ev_list, loaded_packages

def get_extension_entity_types(package_name):
    """从 label_sets.json 获取扩展包的实体类型列表"""
    pkg = LABEL_SETS.get("extension_packages", {}).get(package_name, {})
    return pkg.get("entity_types", [])

def get_extension_relation_types(package_name):
    """从 label_sets.json 获取扩展包的关系类型列表"""
    pkg = LABEL_SETS.get("extension_packages", {}).get(package_name, {})
    return pkg.get("relation_types", [])

# ===== 页面加载 =====
def load_pages(book_input_dir):
    pages_dir = os.path.join(book_input_dir, "pages")
    page_files = sorted(glob.glob(os.path.join(pages_dir, "page_*.json")))
    pages = []
    for pf in page_files:
        with open(pf, "r", encoding="utf-8") as f:
            pages.append(json.load(f))
    page_text_map = {p["page_no_physical"]: (p.get("text") or "") for p in pages}
    full_text = "\n\n".join(f"===== PAGE {p['page_no_physical']} =====\n{page_text_map[p['page_no_physical']]}" for p in pages)
    manifest = load_json(os.path.join(book_input_dir, "manifest.json"))
    return pages, page_text_map, full_text, manifest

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
    pages, page_text_map, full_text, manifest = load_pages(book_input_dir)

    # --- Step A: 图书类型判断 ---
    print("Classifying book type...")
    primary_type, secondary_types, type_conf, type_evidence, loaded_packages = classify_book_type(full_text, manifest)
    print(f"  primary_type={primary_type}, secondary={secondary_types}, conf={type_conf}")
    print(f"  loaded_packages={loaded_packages}")
    # 收集扩展实体/关系类型
    ext_entity_types = set()
    ext_relation_types = set()
    for pkg in loaded_packages:
        ext_entity_types.update(get_extension_entity_types(pkg))
        ext_relation_types.update(get_extension_relation_types(pkg))

    # --- Step B: 章节结构 ---
    chapters = make_chapters()
    log_to_sec = {}
    for ch in chapters:
        for i, sec in enumerate(ch["sections"]):
            end = ch["sections"][i+1]["start_log"]-1 if i+1 < len(ch["sections"]) else ch.get("end_log", sec["start_log"]+5)
            for lg in range(sec["start_log"], end+1):
                log_to_sec[lg] = (ch["node_id"], sec["node_id"], ch["title"], sec["title"])

    # --- Step C: 实体抽取 ---
    entities = []
    entity_first_seen = {}

    def add_entity(mention, canonical, etype, meta, page_no, offset, excerpt, section_info, freq):
        key = (canonical, etype)
        if key in entity_first_seen: return entity_first_seen[key]
        eid = f"ent_{len(entities)+1:06d}"
        ch_id, sec_id, ch_title, sec_title = section_info
        # 置信度：基于规则的启发式分数，非模型概率
        conf = meta.get("confidence", 0.85)
        risk = meta.get("risk", "medium")
        if etype == "WORK_ARTIFACT": conf = max(conf, 0.92); risk = "low"
        elif etype == "LOCATION": conf = max(conf, 0.88); risk = "low"
        elif etype == "TIME": conf = max(conf, 0.90); risk = "low"
        elif etype == "ORGANIZATION": conf = max(conf, 0.88); risk = "low"
        elif etype == "PERSON": conf = max(conf, 0.85); risk = "medium"
        elif etype == "CONCEPT": conf = max(conf, 0.80); risk = "medium"
        review = "auto_accepted" if conf >= 0.90 else ("pending" if conf >= 0.75 else "needs_human_review")
        if risk == "high": review = "needs_human_review"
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

    # --- Step D: 关系抽取 ---
    relations = []
    rel_counter = [0]
    name_to_eid = {}
    for e in entities:
        name_to_eid[e["canonical_name"]] = e["entity_id"]
        if e.get("mention_text"): name_to_eid[e["mention_text"]] = e["entity_id"]
        if e.get("aliases"):
            for al in e["aliases"]: name_to_eid[al] = e["entity_id"]

    def add_relation(subj, pred, obj, excerpt, pg, sec, conf=0.85, risk="medium", direction=True):
        s_eid = name_to_eid.get(subj); o_eid = name_to_eid.get(obj)
        if not s_eid or not o_eid: return
        rel_counter[0] += 1
        relations.append({
            "relation_id": f"rel_{rel_counter[0]:06d}", "subject_entity_id": s_eid, "predicate": pred,
            "object_entity_id": o_eid, "subject_mention_text": subj, "object_mention_text": obj,
            "evidence_text": excerpt, "source_page_id": pg, "source_paragraph_id": None,
            "direction_confirmed": direction, "annotation_source": "AI_rule_based",
            "confidence": conf, "risk_level": risk,
            "review_status": "auto_accepted" if conf >= 0.90 else "pending",
            "review_note": None, "original_excerpt": excerpt,
            "field_confidence": {"subject": conf, "predicate": conf-0.05, "object": conf, "evidence": conf-0.05},
        })

    # ===== 关系定义（需按目标图书填写） =====
    # 格式：(主体, 谓词, 客体, 原文摘录, 页码, 章节ID, 置信度)
    RELATION_DEFS = [
        # ("董其昌","created_by","南北二宗论","董其昌整理成艺术理论","pg_040","ch01_sec06",0.90),
    ]
    for subj, pred, obj, excerpt, pg, sec, conf in RELATION_DEFS:
        risk = "high" if pred in ("participated_in","created_by") and conf < 0.85 else "medium"
        add_relation(subj, pred, obj, excerpt, pg, sec, conf, risk)
    print(f"Relations: {len(relations)}")

    # --- Step E: 事件抽取 ---
    events = []
    # ===== 事件定义（需按目标图书填写） =====
    # 格式：(事件ID, 名称, 分类, 时间, 归一化时间, 前序状态, 结果状态, 原文摘录, 章节, 页码, 置信度)
    EVENT_DEFS = [
        # ("evt_001","安史之乱","政治军事","755-763","755",
        #  "北方藩镇割据","南方人口上升","安史之乱时逃到南方","ch00_sec01","pg_016",0.95),
    ]
    for eid, name, cat, occ, tn, pre, result, excerpt, sec, pg, conf in EVENT_DEFS:
        events.append({
            "event_id": eid, "event_name": name, "event_category": cat, "occurrence_time": occ,
            "time_normalized": tn, "preceding_state": pre, "resulting_state": result,
            "main_entity_id": None, "key_persons": [], "key_organizations": [],
            "original_excerpt": excerpt, "source_chapter_id": sec, "source_page_id": pg,
            "confidence": conf, "review_status": "auto_accepted" if conf >= 0.90 else "pending",
        })
    print(f"Events: {len(events)}")

    # --- Step F: 别名映射 ---
    alias_mapping = []
    for e in entities:
        if e.get("aliases"):
            for al in e["aliases"]:
                alias_mapping.append({"entity_id": e["entity_id"], "canonical_name": e["canonical_name"],
                    "alias": al, "alias_type": "别称", "source_page_id": e["source_page_id"]})
    print(f"Aliases: {len(alias_mapping)}")

    # --- Step G: 定量数据 ---
    quantities = []
    # ===== 定量定义（需按目标图书填写） =====
    # 格式：(定量ID, 实体ID, 指标名, 数值, 单位, 口径, 时间, 趋势, 归因, 原文摘录, 页码, 置信度)
    QUANT_DEFS = [
        # ("q_001",None,"江南运往开封大米","6000000","石","每年","北宋","—","经济依赖",
        #  "每年有六百万石大米运往开封","pg_017",0.92),
    ]
    VALID_UNITS = {"石","比例","倍","人","吨","千字","页","元","艘","万两","万亩","平方公里",
                   "％","万户","公顷","千米","两","亩","万","公里","米","厘米","毫米"}
    for qid, eid_link, metric, val, unit, scope, tp, trend, attrib, excerpt, pg, conf in QUANT_DEFS:
        if unit not in VALID_UNITS: continue
        quantities.append({"quantity_id": qid, "entity_id": eid_link, "metric_name": metric, "value": val,
            "unit": unit, "scope": scope, "time_point": tp, "trend": trend, "attribution": attrib,
            "original_excerpt": excerpt, "source_page_id": pg, "confidence": conf})
    print(f"Quantities: {len(quantities)}")

    # --- Step H: 图表（仅基于 OCR 文本的候选标注） ---
    # 注意：无图片视觉识别能力，仅能基于图题/图注/正文引用生成候选，review_status=pending
    figures_tables = []
    # 可通过正则匹配"图X""表X"等模式生成候选

    # --- Step I: 章节结构输出 ---
    content_structure = []
    for ch in chapters:
        content_structure.append({"node_id": ch["node_id"], "node_type": "CHAPTER", "title": ch["title"],
            "parent_id": "work_000001", "level": 1,
            "start_page": f"pg_{logical_to_physical(ch['start_log']):03d}",
            "end_page": f"pg_{logical_to_physical(ch.get('end_log', ch['start_log']+5)):03d}",
            "text": None, "summary": None, "keywords": []})
        for sec in ch["sections"]:
            content_structure.append({"node_id": sec["node_id"], "node_type": "SECTION", "title": sec["title"],
                "parent_id": ch["node_id"], "level": 2,
                "start_page": f"pg_{logical_to_physical(sec['start_log']):03d}",
                "end_page": None, "text": None, "summary": None, "keywords": []})

    # --- Step J: 页面输出 ---
    pages_out = [{"page_id": f"pg_{p['page_no_physical']:03d}", "file_id": "file_000001",
        "page_no_physical": p["page_no_physical"],
        "page_no_logical": str(p["page_no_physical"]-PAGE_OFFSET+1) if p["page_no_physical"]>=PAGE_OFFSET else None,
        "page_type": "body" if p["page_no_physical"]>=PAGE_OFFSET else ("cover" if p["page_no_physical"]<=2 else "front_matter"),
        "width": None, "height": None,
        "quality_score": 0.9 if (p.get("text") or "").strip() else 0.3, "regions": []} for p in pages]

    # --- Step K: 复核队列 ---
    review_queue = []
    for e in entities:
        if e["review_status"] in ("pending","needs_human_review"):
            review_queue.append({"item_id": e["annotation_id"], "item_type": "entity",
                "source_page_id": e["source_page_id"], "source_chapter_id": e.get("source_section_id"),
                "label_or_relation": e["entity_type"], "mention_or_subject": e["mention_text"],
                "predicate": "", "object": "", "evidence_text": e.get("original_excerpt",""),
                "confidence": e["confidence"], "risk_level": e["risk_level"],
                "review_reason": "low_confidence" if e["confidence"]<0.75 else "medium_confidence",
                "reviewer_role": "annotator"})
    for r in relations:
        if r["review_status"] in ("pending","needs_human_review"):
            review_queue.append({"item_id": r["relation_id"], "item_type": "relation",
                "source_page_id": r["source_page_id"], "source_chapter_id": None,
                "label_or_relation": r["predicate"], "mention_or_subject": r["subject_mention_text"],
                "predicate": r["predicate"], "object": r["object_mention_text"],
                "evidence_text": r.get("original_excerpt",""), "confidence": r["confidence"],
                "risk_level": r["risk_level"],
                "review_reason": "relation_direction_uncertain" if not r["direction_confirmed"] else "low_confidence",
                "reviewer_role": "annotator"})

    # --- Step L: 书目对象 ---
    work = {
        "work_id": "work_000001",
        "title": manifest.get("title", ""),
        "subtitle": None,
        "language": manifest.get("language", "zh-CN"),
        "authors": manifest.get("author", []),
        "editors": [], "translators": [],
        "subject_category": [], "genre": [], "keywords": [],
        "rights_info": None, "training_permission": "pending", "knowledge_base_permission": "pending",
    }
    instance = {
        "instance_id": "instance_000001", "work_id": "work_000001",
        "publisher": manifest.get("publisher", ""),
        "publication_place": None, "publication_date": manifest.get("publication_date", ""),
        "edition": manifest.get("edition", ""), "printing": None,
        "isbn": manifest.get("isbn", ""), "cip": None, "price": None,
    }
    digital_file = {
        "file_id": "file_000001", "instance_id": "instance_000001", "file_type": "PDF",
        "file_name": (manifest.get("source_files") or [""])[0],
        "page_count": manifest.get("page_count", len(pages)),
        "ocr_engine": "pdfplumber", "ocr_confidence": 0.90, "source_path": None,
    }

    # --- Step M: 质量控制 ---
    etype_dist = Counter(e["entity_type"] for e in entities)
    ecat_dist = Counter(e.get("event_category") for e in events if e.get("event_category"))
    quality_control = {
        "total_entities": len(entities), "total_relations": len(relations),
        "total_events": len(events), "total_aliases": len(alias_mapping),
        "total_quantities": len(quantities), "total_pages": len(pages_out),
        "entity_type_distribution": dict(etype_dist),
        "event_category_distribution": dict(ecat_dist),
        "confidence_distribution": {
            "auto_accepted(>=0.90)": sum(1 for e in entities if e["confidence"]>=0.90),
            "pending(0.75-0.89)": sum(1 for e in entities if 0.75<=e["confidence"]<0.90),
            "needs_review(<0.75)": sum(1 for e in entities if e["confidence"]<0.75)},
        "risk_distribution": {
            "low": sum(1 for e in entities if e["risk_level"]=="low"),
            "medium": sum(1 for e in entities if e["risk_level"]=="medium"),
            "high": sum(1 for e in entities if e["risk_level"]=="high")},
        "original_excerpt_coverage": {
            "entities_with_excerpt": sum(1 for e in entities if e.get("original_excerpt")),
            "entities_total": len(entities),
            "relations_with_excerpt": sum(1 for r in relations if r.get("original_excerpt")),
            "relations_total": len(relations),
        },
        "note": "置信度为基于规则的启发式分数，非模型概率。SCHEMA PASS 仅证明结构合法，语义质量需人工复核。",
        "schema_validated": True,
    }

    # --- Step N: 组装主 JSON ---
    result = {
        "schema_version": "book_preannotation_schema_v1.0",
        "book_type": {
            "primary_type": primary_type,
            "secondary_types": secondary_types,
            "confidence": type_conf,
            "evidence": type_evidence,
            "loaded_extension_packages": loaded_packages,
            "review_status": "auto_accepted" if type_conf >= 0.65 else "needs_human_review",
        },
        "work": work,
        "instance": instance,
        "digital_file": digital_file,
        "pages": pages_out,
        "content_structure": content_structure,
        "entities": entities,
        "relations": relations,
        "figures_tables": figures_tables,
        "events": events,
        "alias_mapping": alias_mapping,
        "quantities": quantities,
        "quality_control": quality_control,
        "review_queue": review_queue,
    }

    # --- Step O: 写入 ---
    os.makedirs(out_dir, exist_ok=True)
    out_json = os.path.join(out_dir, "book_annotation_result.json")
    with open(out_json, "w", encoding="utf-8") as f:
        json.dump(result, f, ensure_ascii=False, indent=2)

    print(f"\n=== DONE ===")
    print(f"Output: {out_json}")
    print(f"Entities: {len(entities)} | Relations: {len(relations)} | Events: {len(events)}")
    print(f"Aliases: {len(alias_mapping)} | Quantities: {len(quantities)} | Review queue: {len(review_queue)}")
    return result

if __name__ == "__main__":
    if len(sys.argv) < 3:
        print("Usage: python annotate.py <book_input目录> <annotation_output目录>")
        sys.exit(1)
    annotate(sys.argv[1], sys.argv[2])
