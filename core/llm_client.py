# -*- coding: utf-8 -*-
import json
import re
import urllib.request
import urllib.error
from typing import Dict, List

from openai import OpenAI

from core.prompts import SYSTEM_PROMPT, build_analysis_prompt, build_more_questions_prompt


def _repair_json_str(s: str) -> str:
    """对模型偶尔输出的非标准/截断 JSON 做轻量级容错修复"""
    # 1. 移除对象或数组末尾多余的尾随逗号
    s = re.sub(r",\s*([}\]])", r"\1", s)
    # 2. 如果因 max_tokens 被截断，尝试自动闭合未关闭的字符串与括号
    in_str = False
    escape = False
    stack = []
    for ch in s:
        if escape:
            escape = False
            continue
        if ch == "\\":
            if in_str:
                escape = True
            continue
        if ch == '"':
            in_str = not in_str
            continue
        if not in_str:
            if ch in "{[":
                stack.append("}" if ch == "{" else "]")
            elif ch in "}]" and stack and stack[-1] == ch:
                stack.pop()

    if in_str or stack:
        repaired = s.rstrip()
        if in_str:
            repaired += '"'
        # 去掉截断处悬挂的逗号或冒号
        repaired = re.sub(r"[,:]\s*$", "", repaired)
        repaired += "".join(reversed(stack))
        repaired = re.sub(r",\s*([}\]])", r"\1", repaired)
        return repaired
    return s


def _extract_json(raw: str) -> Dict:
    """稳健提取并容错修复模型返回的 JSON"""
    text = raw.strip()
    candidates = [text]

    match = re.search(r"```(?:json)?\s*(\{.*?\})\s*```", text, re.DOTALL)
    if match:
        candidates.insert(0, match.group(1).strip())

    start = text.find("{")
    end = text.rfind("}")
    if start != -1:
        if end > start:
            candidates.append(text[start:end + 1])
        candidates.append(text[start:])

    last_err = None
    for cand in candidates:
        for attempt in (cand, _repair_json_str(cand)):
            try:
                parsed = json.loads(attempt, strict=False)
                if isinstance(parsed, dict):
                    return parsed
            except json.JSONDecodeError as exc:
                last_err = exc

    raise ValueError(f"模型返回的 JSON 格式解析失败：{last_err}")


def _call_anthropic_native(api_key: str, base_url: str, model: str, user_prompt: str) -> Dict:
    """原生支持 Anthropic Claude Messages API"""
    endpoint = base_url.rstrip("/")
    if not endpoint.endswith("/messages"):
        if endpoint.endswith("/v1"):
            endpoint = f"{endpoint}/messages"
        else:
            endpoint = f"{endpoint}/v1/messages"

    payload = json.dumps({
        "model": model,
        "max_tokens": 8192,
        "temperature": 0.35,
        "system": SYSTEM_PROMPT,
        "messages": [{"role": "user", "content": user_prompt}],
    }).encode("utf-8")

    req = urllib.request.Request(
        endpoint,
        data=payload,
        headers={
            "Content-Type": "application/json",
            "x-api-key": api_key,
            "anthropic-version": "2023-06-01",
        },
        method="POST",
    )

    try:
        with urllib.request.urlopen(req, timeout=180) as resp:
            body = json.loads(resp.read().decode("utf-8"))
    except urllib.error.HTTPError as e:
        err_body = e.read().decode("utf-8", errors="ignore")
        raise RuntimeError(f"Claude 接口调用失败 ({e.code})：{err_body}")
    except Exception as e:
        raise RuntimeError(f"Claude 接口调用失败：{e}")

    blocks = body.get("content", [])
    content = "".join(b.get("text", "") for b in blocks if b.get("type") == "text")
    result = _extract_json(content)
    usage = body.get("usage", {})
    result["_usage"] = {
        "prompt_tokens": usage.get("input_tokens", 0),
        "completion_tokens": usage.get("output_tokens", 0),
        "total_tokens": usage.get("input_tokens", 0) + usage.get("output_tokens", 0),
    }
    return result


def _call_llm(api_key: str, base_url: str, model: str, user_prompt: str) -> Dict:
    if not api_key or not api_key.strip():
        raise ValueError("请先在右上角【模型设置】中填写有效的 API Key")

    clean_key = api_key.strip()
    clean_url = (base_url or "https://api.deepseek.com/v1").strip().rstrip("/")
    clean_model = (model or "deepseek-chat").strip()

    if "api.anthropic.com" in clean_url.lower():
        return _call_anthropic_native(clean_key, clean_url, clean_model, user_prompt)

    client = OpenAI(
        api_key=clean_key,
        base_url=clean_url,
        timeout=180.0,
    )

    kwargs = {
        "model": clean_model,
        "messages": [
            {"role": "system", "content": SYSTEM_PROMPT},
            {"role": "user", "content": user_prompt},
        ],
        "temperature": 0.35,
        "max_tokens": 8192,
    }

    try:
        resp = client.chat.completions.create(
            **kwargs,
            response_format={"type": "json_object"},
        )
    except Exception as e:
        err_msg = str(e).lower()
        if "response_format" in err_msg or "json_object" in err_msg or "400" in err_msg:
            resp = client.chat.completions.create(**kwargs)
        else:
            raise RuntimeError(f"模型接口调用失败：{e}")

    content = resp.choices[0].message.content or ""
    result = _extract_json(content)

    usage = {}
    if getattr(resp, "usage", None):
        usage = {
            "prompt_tokens": getattr(resp.usage, "prompt_tokens", 0),
            "completion_tokens": getattr(resp.usage, "completion_tokens", 0),
            "total_tokens": getattr(resp.usage, "total_tokens", 0),
        }
    result["_usage"] = usage
    return result


def analyze_project(
    context: str,
    role: str,
    seniority: str,
    source_type: str,
    api_key: str,
    base_url: str,
    model: str,
    total_files: int = 0,
) -> Dict:
    user_prompt = build_analysis_prompt(
        context=context,
        role=role or "软件开发工程师",
        seniority=seniority or "1-3年",
        source_type=source_type or "local",
        total_files=total_files,
    )
    return _call_llm(api_key, base_url, model, user_prompt)


def generate_more_questions(
    context: str,
    role: str,
    seniority: str,
    existing_questions: List[str],
    api_key: str,
    base_url: str,
    model: str,
    count: int = 5,
) -> Dict:
    start_id = len(existing_questions) + 1
    user_prompt = build_more_questions_prompt(
        context=context,
        role=role or "软件开发工程师",
        seniority=seniority or "1-3年",
        existing_questions=existing_questions,
        count=count,
        start_id=start_id,
    )
    return _call_llm(api_key, base_url, model, user_prompt)
