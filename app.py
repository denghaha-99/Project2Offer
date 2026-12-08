# -*- coding: utf-8 -*-
import os
import threading
import webbrowser
from pathlib import Path
from typing import Optional

from dotenv import load_dotenv
from fastapi import FastAPI, File, HTTPException, UploadFile
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import FileResponse
from fastapi.staticfiles import StaticFiles
from pydantic import BaseModel

from core.doc_parser import parse_uploaded_document
from core.llm_client import analyze_project, generate_more_questions
from core.scanner import scan_git_repo, scan_local_project

BASE_DIR = Path(__file__).resolve().parent
WEB_DIR = BASE_DIR / "web"

load_dotenv(BASE_DIR / ".env")

app = FastAPI(title="Project2Offer", version="1.0.0")

app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_methods=["*"],
    allow_headers=["*"],
)


class LocalScanRequest(BaseModel):
    path: str
    max_chars: int = 55000


class GitScanRequest(BaseModel):
    repo_url: str
    max_chars: int = 55000


class AnalyzeRequest(BaseModel):
    context: str
    role: str = "后端开发工程师"
    seniority: str = "1-3年"
    source_type: str = "local"
    total_files: int = 0
    api_key: Optional[str] = None
    base_url: Optional[str] = None
    model: Optional[str] = None


class MoreQuestionsRequest(BaseModel):
    context: str
    role: str = "后端开发工程师"
    seniority: str = "1-3年"
    existing_questions: list[str] = []
    count: int = 5
    api_key: Optional[str] = None
    base_url: Optional[str] = None
    model: Optional[str] = None


@app.get("/api/defaults")
def get_defaults():
    """返回本地 .env 中预置的默认模型信息（不直接明文暴露完整 Key）"""
    env_key = os.getenv("LLM_API_KEY", "").strip()
    return {
        "base_url": os.getenv("LLM_BASE_URL", "https://api.deepseek.com/v1"),
        "model": os.getenv("LLM_MODEL", "deepseek-chat"),
        "has_env_key": bool(env_key and env_key != "your_api_key_here"),
    }


@app.post("/api/scan/local")
def api_scan_local(req: LocalScanRequest):
    try:
        return scan_local_project(req.path, max_chars=req.max_chars)
    except Exception as e:
        raise HTTPException(status_code=400, detail=str(e))


@app.post("/api/scan/git")
def api_scan_git(req: GitScanRequest):
    try:
        return scan_git_repo(req.repo_url, max_chars=req.max_chars)
    except Exception as e:
        raise HTTPException(status_code=400, detail=str(e))


@app.post("/api/scan/doc")
async def api_scan_doc(file: UploadFile = File(...)):
    try:
        content = await file.read()
        if len(content) > 20 * 1024 * 1024:
            raise ValueError("单个文档大小不能超过 20MB")
        return parse_uploaded_document(file.filename or "document.txt", content)
    except Exception as e:
        raise HTTPException(status_code=400, detail=str(e))


@app.post("/api/analyze")
def api_analyze(req: AnalyzeRequest):
    if not req.context or len(req.context.strip()) < 30:
        raise HTTPException(status_code=400, detail="待分析内容过短，请先扫描项目或上传文档。")

    api_key = (req.api_key or "").strip() or os.getenv("LLM_API_KEY", "").strip()
    base_url = (req.base_url or "").strip() or os.getenv("LLM_BASE_URL", "https://api.deepseek.com/v1").strip()
    model = (req.model or "").strip() or os.getenv("LLM_MODEL", "deepseek-chat").strip()

    try:
        return analyze_project(
            context=req.context,
            role=req.role,
            seniority=req.seniority,
            source_type=req.source_type,
            api_key=api_key,
            base_url=base_url,
            model=model,
            total_files=req.total_files,
        )
    except Exception as e:
        raise HTTPException(status_code=400, detail=str(e))


@app.post("/api/more-questions")
def api_more_questions(req: MoreQuestionsRequest):
    if not req.context or len(req.context.strip()) < 30:
        raise HTTPException(status_code=400, detail="缺少项目上下文")

    api_key = (req.api_key or "").strip() or os.getenv("LLM_API_KEY", "").strip()
    base_url = (req.base_url or "").strip() or os.getenv("LLM_BASE_URL", "https://api.deepseek.com/v1").strip()
    model = (req.model or "").strip() or os.getenv("LLM_MODEL", "deepseek-chat").strip()

    try:
        return generate_more_questions(
            context=req.context,
            role=req.role,
            seniority=req.seniority,
            existing_questions=req.existing_questions,
            api_key=api_key,
            base_url=base_url,
            model=model,
            count=req.count,
        )
    except Exception as e:
        raise HTTPException(status_code=400, detail=str(e))


@app.get("/")
def serve_index():
    return FileResponse(WEB_DIR / "index.html")


if WEB_DIR.exists():
    app.mount("/static", StaticFiles(directory=str(WEB_DIR)), name="static")


def main():
    import uvicorn

    host = "127.0.0.1"
    port = 8765
    url = f"http://{host}:{port}"

    def open_browser():
        import time
        time.sleep(1.0)
        webbrowser.open(url)

    print(f"Project2Offer 已启动：{url}")
    threading.Thread(target=open_browser, daemon=True).start()
    uvicorn.run(app, host=host, port=port, log_level="warning")


if __name__ == "__main__":
    main()
