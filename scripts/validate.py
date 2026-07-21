# -*- coding: utf-8 -*-
"""
Step 4: Schema 校验 + 语义质量校验脚本

用法：
  python validate.py <book_annotation_result.json>

依赖：jsonschema（pip install jsonschema）

两级校验：
  1. Schema 校验：JSON 结构是否符合 book_preannotation_schema_v1.0.json
     - SCHEMA PASS 只证明结构合法，不证明语义质量合格
  2. 语义质量校验：检查规范要求的强制项（Schema 中允许为空但规范要求必须存在）
     - original_excerpt 覆盖率（实体/关系/事件/定量都应 100%）
     - source_page_id / source_section_id 是否缺失
     - 置信度与复核状态是否一致
     - 事件分类是否覆盖
     - 输出 SEMANTIC PASS / WARN / FAIL
"""
import os, sys, json
import jsonschema
from collections import Counter

SKILL_DIR = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
SCHEMA_PATH = os.path.join(SKILL_DIR, "schema", "book_preannotation_schema_v1.0.json")

def validate(json_path):
    with open(json_path, "r", encoding="utf-8") as f:
        data = json.load(f)
    with open(SCHEMA_PATH, "r", encoding="utf-8") as f:
        schema = json.load(f)

    # ===== Level 1: Schema 结构校验 =====
    print("=" * 60)
    print("Level 1: Schema 结构校验")
    print("=" * 60)
    try:
        jsonschema.validate(instance=data, schema=schema)
        print("  ✓ SCHEMA PASS — JSON 结构符合 schema v1.0")
    except jsonschema.ValidationError as e:
        print(f"  ✗ SCHEMA FAIL: {e.message}")
        print(f"    Path: {list(e.absolute_path)}")
        sys.exit(1)

    # ===== 基础统计 =====
    ents = data["entities"]
    rels = data["relations"]
    events = data["events"]
    aliases = data.get("alias_mapping", [])
    quantities = data.get("quantities", [])
    review_queue = data.get("review_queue", [])

    print(f"\n  Entities: {len(ents)}")
    print(f"  Relations: {len(rels)}")
    print(f"  Events: {len(events)}")
    print(f"  Aliases: {len(aliases)}")
    print(f"  Quantities: {len(quantities)}")
    print(f"  Pages: {len(data['pages'])}")
    print(f"  Content structure: {len(data['content_structure'])}")
    print(f"  Review queue: {len(review_queue)}")

    etype = Counter(e["entity_type"] for e in ents)
    print(f"\n  Entity types: {dict(etype)}")
    ecat = Counter(e.get("event_category") for e in events if e.get("event_category"))
    print(f"  Event categories: {dict(ecat)}")

    # ===== Level 2: 语义质量校验 =====
    print("\n" + "=" * 60)
    print("Level 2: 语义质量校验")
    print("=" * 60)
    warnings = []
    errors = []

    # 2.1 original_excerpt 覆盖率（规范强制，schema 可选）
    print("\n  [2.1] original_excerpt 原文摘录覆盖率（规范强制项）:")
    ent_with = sum(1 for e in ents if e.get("original_excerpt"))
    ent_pct = ent_with * 100 // max(len(ents), 1)
    status = "✓" if ent_pct == 100 else ("⚠" if ent_pct >= 90 else "✗")
    print(f"    {status} 实体: {ent_with}/{len(ents)} ({ent_pct}%)")
    if ent_pct < 100:
        missing = [e["entity_id"] for e in ents if not e.get("original_excerpt")][:5]
        msg = f"实体 original_excerpt 缺失: {len(ents)-ent_with} 个 (如 {missing})"
        (errors if ent_pct < 90 else warnings).append(msg)

    rel_with = sum(1 for r in rels if r.get("original_excerpt"))
    rel_pct = rel_with * 100 // max(len(rels), 1)
    status = "✓" if rel_pct == 100 else ("⚠" if rel_pct >= 90 else "✗")
    print(f"    {status} 关系: {rel_with}/{len(rels)} ({rel_pct}%)")
    if rel_pct < 100 and rels:
        msg = f"关系 original_excerpt 缺失: {len(rels)-rel_with} 个"
        (errors if rel_pct < 90 else warnings).append(msg)

    evt_with = sum(1 for e in events if e.get("original_excerpt"))
    evt_pct = evt_with * 100 // max(len(events), 1)
    status = "✓" if evt_pct == 100 else ("⚠" if evt_pct >= 90 else "✗")
    print(f"    {status} 事件: {evt_with}/{len(events)} ({evt_pct}%)")
    if evt_pct < 100 and events:
        msg = f"事件 original_excerpt 缺失: {len(events)-evt_with} 个"
        (errors if evt_pct < 90 else warnings).append(msg)

    quant_with = sum(1 for q in quantities if q.get("original_excerpt"))
    quant_pct = quant_with * 100 // max(len(quantities), 1)
    status = "✓" if quant_pct == 100 else ("⚠" if quant_pct >= 90 else "✗")
    print(f"    {status} 定量: {quant_with}/{len(quantities)} ({quant_pct}%)")
    if quant_pct < 100 and quantities:
        msg = f"定量 original_excerpt 缺失: {len(quantities)-quant_with} 个"
        (errors if quant_pct < 90 else warnings).append(msg)

    # 2.2 来源定位完整性
    print("\n  [2.2] 来源定位完整性:")
    no_page = sum(1 for e in ents if not e.get("source_page_id"))
    no_sec = sum(1 for e in ents if not e.get("source_section_id"))
    print(f"    实体缺 source_page_id: {no_page}/{len(ents)}")
    print(f"    实体缺 source_section_id: {no_sec}/{len(ents)}")
    if no_page > 0:
        warnings.append(f"{no_page} 个实体缺少 source_page_id")
    if no_sec > 0:
        warnings.append(f"{no_sec} 个实体缺少 source_section_id")

    # 2.3 置信度与复核状态一致性
    print("\n  [2.3] 置信度与复核状态一致性:")
    inconsistent = 0
    for e in ents:
        c = e.get("confidence", 0)
        rs = e.get("review_status", "")
        if c >= 0.90 and rs not in ("auto_accepted", "confirmed"):
            inconsistent += 1
        elif 0.75 <= c < 0.90 and rs not in ("pending", "needs_human_review", "confirmed", "modified"):
            inconsistent += 1
        elif c < 0.75 and rs not in ("needs_human_review", "rejected"):
            inconsistent += 1
    status = "✓" if inconsistent == 0 else "⚠"
    print(f"    {status} 不一致实体: {inconsistent}/{len(ents)}")
    if inconsistent > 0:
        warnings.append(f"{inconsistent} 个实体的置信度与复核状态不一致")

    # 2.4 事件分类覆盖
    print("\n  [2.4] 事件分类覆盖:")
    no_cat = sum(1 for e in events if not e.get("event_category"))
    print(f"    事件缺 event_category: {no_cat}/{len(events)}")
    if no_cat > 0:
        warnings.append(f"{no_cat} 个事件缺少 event_category")

    # 2.5 别名映射完整性
    print("\n  [2.5] 别名映射完整性:")
    ents_with_alias = sum(1 for e in ents if e.get("aliases"))
    alias_entities = set(a.get("entity_id") for a in aliases)
    print(f"    有别名的实体: {ents_with_alias}")
    print(f"    别名映射记录数: {len(aliases)}")
    if ents_with_alias > 0 and len(aliases) == 0:
        warnings.append(f"{ents_with_alias} 个实体有 aliases 但 alias_mapping 为空")

    # 2.6 复核队列覆盖
    print("\n  [2.6] 复核队列覆盖:")
    pending_ents = sum(1 for e in ents if e.get("review_status") in ("pending", "needs_human_review"))
    pending_rels = sum(1 for r in rels if r.get("review_status") in ("pending", "needs_human_review"))
    rq_ents = sum(1 for r in review_queue if r.get("item_type") == "entity")
    rq_rels = sum(1 for r in review_queue if r.get("item_type") == "relation")
    print(f"    待复核实体: {pending_ents} | 队列中实体: {rq_ents}")
    print(f"    待复核关系: {pending_rels} | 队列中关系: {rq_rels}")
    if pending_ents != rq_ents:
        warnings.append(f"待复核实体({pending_ents})与队列实体({rq_ents})数量不一致")
    if pending_rels != rq_rels:
        warnings.append(f"待复核关系({pending_rels})与队列关系({rq_rels})数量不一致")

    # ===== 语义质量总结 =====
    print("\n" + "=" * 60)
    if errors:
        print(f"  ✗ SEMANTIC FAIL — {len(errors)} 个错误, {len(warnings)} 个警告")
        for e in errors:
            print(f"    ✗ {e}")
        for w in warnings:
            print(f"    ⚠ {w}")
        print("\n  ⚠ 注意: SCHEMA PASS 仅证明结构合法，语义质量需人工复核。")
        print("     置信度为基于规则的启发式分数，非模型概率。")
    elif warnings:
        print(f"  ⚠ SEMANTIC WARN — {len(warnings)} 个警告")
        for w in warnings:
            print(f"    ⚠ {w}")
        print("\n  ⚠ 注意: SCHEMA PASS 仅证明结构合法，语义质量需人工复核。")
        print("     置信度为基于规则的启发式分数，非模型概率。")
    else:
        print("  ✓ SEMANTIC PASS — 语义质量校验通过")
        print("\n  ⚠ 注意: SCHEMA PASS + SEMANTIC PASS 证明结构与规范项合格，")
        print("     但仍需人工复核高风险标注。置信度为规则启发式分数，非模型概率。")
    print("=" * 60)

if __name__ == "__main__":
    if len(sys.argv) < 2:
        print("Usage: python validate.py <book_annotation_result.json>")
        sys.exit(1)
    validate(sys.argv[1])
