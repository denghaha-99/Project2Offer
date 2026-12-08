# -*- coding: utf-8 -*-
import io
from pathlib import Path
from typing import Dict

from core.sanitizer import sanitize_text
from core.scanner import estimate_tokens


def parse_uploaded_document(filename: str, content_bytes: bytes, max_chars: int = 40000) -> Dict:
    """
    解析非技术或通用实践产物文档（支持 PDF / DOCX / MD / TXT），并执行隐私脱敏。
    """
    ext = Path(filename).suffix.lower()
    raw_text = ""

    if ext in {".md", ".txt", ".csv", ".json", ".yaml", ".yml"}:
        raw_text = content_bytes.decode("utf-8", errors="ignore")
    elif ext == ".pdf":
        pages = []
        try:
            import pymupdf
            with pymupdf.open(stream=content_bytes, filetype="pdf") as doc:
                for idx, page in enumerate(doc):
                    txt = page.get_text("text") or ""
                    if txt.strip():
                        pages.append(f"--- 第 {idx + 1} 页 ---\n{txt}")
        except ImportError:
            try:
                from pypdf import PdfReader
                reader = PdfReader(io.BytesIO(content_bytes))
                for idx, page in enumerate(reader.pages):
                    txt = page.extract_text() or ""
                    if txt.strip():
                        pages.append(f"--- 第 {idx + 1} 页 ---\n{txt}")
            except ImportError:
                raise RuntimeError("缺少 PDF 解析依赖，请执行 pip install pypdf 或 pymupdf")
        raw_text = "\n\n".join(pages)
    elif ext == ".docx":
        try:
            from docx import Document
            doc = Document(io.BytesIO(content_bytes))
            parts = [p.text for p in doc.paragraphs if p.text.strip()]
            for table in doc.tables:
                for row in table.rows:
                    cells = [c.text.strip() for c in row.cells if c.text.strip()]
                    if cells:
                        parts.append(" | ".join(cells))
            raw_text = "\n".join(parts)
        except ImportError:
            raise RuntimeError("缺少 python-docx 依赖，请执行 pip install python-docx")
    else:
        raise ValueError(f"暂不支持的文件格式：{ext}（目前支持 .pdf, .docx, .md, .txt）")

    if not raw_text.strip():
        raise ValueError("未能从文档中提取到有效文本内容（如果是纯扫描图片 PDF，请先转为可复制文本）")

    if len(raw_text) > max_chars:
        raw_text = raw_text[:max_chars] + "\n\n... [文档内容过长已截断] ..."

    cleaned, stats = sanitize_text(raw_text)
    context = f"# 实践产物文档: {filename}\n\n{cleaned}"

    return {
        "project_name": Path(filename).stem,
        "source_type": "document",
        "total_files": 1,
        "included_files": 1,
        "included_file_list": [filename],
        "tree": filename,
        "sanitize_stats": stats,
        "estimated_tokens": estimate_tokens(context),
        "context": context,
    }
