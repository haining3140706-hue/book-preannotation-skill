# -*- coding: utf-8 -*-
"""
Step 1: PDF 文本提取脚本（通用模板）

用法：
  python extract_pdf.py <PDF路径> <输出目录>

输出：
  <输出目录>/manifest.json     # 元数据
  <输出目录>/full_text.txt      # 全文（含 ===== PAGE N ===== 分页标记）
  <输出目录>/pages/page_XXXXXX.json  # 逐页 JSON

依赖：pdfplumber（pip install pdfplumber）

适配要点：
  - 不同 PDF 的版权页位置不同，需调整扫描范围（默认前 12 页）
  - 部分扫描版 PDF 可能需要 OCR 预处理
"""
import os, sys, json, re
import pdfplumber

def extract(pdf_path, out_dir):
    pages_dir = os.path.join(out_dir, "pages")
    os.makedirs(pages_dir, exist_ok=True)
    full_text_parts = []
    meta = {"title": "", "author": [], "publisher": "", "isbn": "", "publication_date": "",
            "edition": "", "language": "zh-CN", "page_count": 0, "file_type": "PDF",
            "source_files": [os.path.basename(pdf_path)]}

    with pdfplumber.open(pdf_path) as pdf:
        total = len(pdf.pages)
        meta["page_count"] = total
        for i, page in enumerate(pdf.pages, start=1):
            text = (page.extract_text() or "").strip()
            page_id = f"page_{i:06d}"
            page_obj = {"page_id": page_id, "page_no_physical": i, "page_no_logical": None,
                        "text": text, "regions": []}
            if text:
                page_obj["regions"].append({
                    "region_id": f"{page_id}_01", "region_type": "body",
                    "bbox": None, "text": text, "reading_order": 1, "ocr_confidence": None})
            with open(os.path.join(pages_dir, f"{page_id}.json"), "w", encoding="utf-8") as f:
                json.dump(page_obj, f, ensure_ascii=False, indent=2)
            full_text_parts.append(f"===== PAGE {i} =====\n{text}")

        # 扫描前 12 页找版权页元数据
        head_text = "\n".join((p.extract_text() or "") for p in pdf.pages[:12])
        m = re.search(r"ISBN[\s:：]*([0-9Xx\-]{10,20})", head_text)
        if m: meta["isbn"] = re.sub(r"[\s]", "", m.group(1))
        m = re.search(r"(20\d{2}|19\d{2})\s*年?", head_text)
        if m: meta["publication_date"] = m.group(1)
        m = re.search(r"著\s*者\s*([^\n，,。；;]{2,20})", head_text)
        if m: meta["author"].append(m.group(1).strip())
        m = re.search(r"出\s*版\s*发?\s*行?\s*([^\n，,。；;]{2,20})", head_text)
        if m: meta["publisher"] = m.group(1).strip()

    with open(os.path.join(out_dir, "full_text.txt"), "w", encoding="utf-8") as f:
        f.write("\n\n".join(full_text_parts))
    with open(os.path.join(out_dir, "manifest.json"), "w", encoding="utf-8") as f:
        json.dump(meta, f, ensure_ascii=False, indent=2)
    print(f"Done: {total} pages, {sum(len(p) for p in full_text_parts)} chars -> {out_dir}")

if __name__ == "__main__":
    if len(sys.argv) < 3:
        print("Usage: python extract_pdf.py <PDF路径> <输出目录>")
        sys.exit(1)
    extract(sys.argv[1], sys.argv[2])
