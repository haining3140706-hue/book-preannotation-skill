# -*- coding: utf-8 -*-
"""
Step 4: Schema 校验脚本

用法：
  python validate.py <book_annotation_result.json>

依赖：jsonschema（pip install jsonschema）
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
    try:
        jsonschema.validate(instance=data, schema=schema)
        print("✓ SCHEMA PASS")
    except jsonschema.ValidationError as e:
        print(f"✗ SCHEMA FAIL: {e.message}")
        print(f"  Path: {list(e.absolute_path)}")
        sys.exit(1)
    # 统计
    ents = data["entities"]
    print(f"\nEntities: {len(ents)}")
    print(f"Relations: {len(data['relations'])}")
    print(f"Events: {len(data['events'])}")
    print(f"Aliases: {len(data.get('alias_mapping',[]))}")
    print(f"Quantities: {len(data.get('quantities',[]))}")
    print(f"Pages: {len(data['pages'])}")
    print(f"Content structure: {len(data['content_structure'])}")
    print(f"Review queue: {len(data.get('review_queue',[]))}")
    etype = Counter(e["entity_type"] for e in ents)
    print(f"\nEntity types: {dict(etype)}")
    ecat = Counter(e.get("event_category") for e in data["events"] if e.get("event_category"))
    print(f"Event categories: {dict(ecat)}")
    with_excerpt = sum(1 for e in ents if e.get("original_excerpt"))
    print(f"\nEntities with original_excerpt: {with_excerpt}/{len(ents)} ({with_excerpt*100//max(len(ents),1)}%)")
    rel_with = sum(1 for r in data["relations"] if r.get("original_excerpt"))
    print(f"Relations with original_excerpt: {rel_with}/{len(data['relations'])}")

if __name__ == "__main__":
    if len(sys.argv) < 2:
        print("Usage: python validate.py <book_annotation_result.json>")
        sys.exit(1)
    validate(sys.argv[1])
