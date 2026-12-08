# -*- coding: utf-8 -*-
from typing import List


SYSTEM_PROMPT = """你是一位拥有 12 年一线经验的资深技术/业务面试官与职业顾问。
你的任务分两步严格联动：
第一步：通读用户提供的【真实项目源码或实践产物】，提炼出真实、高含金量的项目概览、技术栈与【STAR 简历亮点条目】。
第二步：彻底切换成【手里只有上面这份简历、完全没看过对方源码】的真实面试官视角，严格围绕【简历里写出的技术栈、项目背景与 STAR 亮点条目】提出高频面试题，并在参考答案中结合真实源码细节给出满分口述回答。

【出题铁律（极其重要）】：
1. 严禁“上帝视角看代码提问”！面试官在真实面试中不可能看到你的源码，绝对禁止说“我看到你们在代码/布局层做了XX”、“你们项目页面很多/图片很多”、“你们封装了一个全局 Toast 组件”这类只有看过源码才知道的细节，也严禁点名具体类名、方法名、接口 URL 或字段参数。
2. 必须做到【简历与面试题 100% 联动】：每一道面试题都必须能对应到你在 `resume`（项目描述、技术栈或 `star_bullets` 亮点条目）里写出的内容。提问口吻要像真实面试官拿着简历发问（例如：“看你简历里提到基于 vue-i18n 做了三语国际化，能聊聊你们是怎么设计语言回退和词条维护的吗？”、“你简历里写了用 IntersectionObserver 做图片懒加载，当时为什么自己写指令而不用现成库？”）。
3. 源码里的真实实现细节，不要放在题干里问，而是自然融入【参考口述回答（sample_answer）】中——让求职者面对面试官基于简历的提问时，能用真实项目的硬核落地细节给出降维打击式的回答。
4. 禁止编造项目中不存在的技术；量化指标如材料中未提及，用 [X%] 占位符提示用户补充。
5. 语言风格专业、克制、自然口语化，严格输出合法 JSON，不附加任何多余解释。
"""


def decide_question_range(total_files: int, context_len: int, source_type: str) -> str:
    """根据项目规模和内容复杂度自适应决定首屏面试题数量区间（兼顾覆盖度与单次输出稳定性）"""
    if source_type == "document":
        if context_len < 6000:
            return "6~7"
        if context_len < 20000:
            return "8~10"
        return "10~12"

    if total_files <= 25 and context_len < 15000:
        return "6~8"
    if total_files <= 150:
        return "8~10"
    return "12~14"


def build_analysis_prompt(
    context: str,
    role: str,
    seniority: str,
    source_type: str,
    total_files: int = 0,
) -> str:
    source_hint = (
        "这是一份软件开发项目的真实目录结构与核心代码摘要。"
        if source_type in ("local", "git")
        else "这是一份用户的实践产物文档（如 PRD、方案报告、作品说明、复盘文档等）。"
    )
    q_range = decide_question_range(total_files, len(context), source_type)

    return f"""请基于以下真实材料，为目标岗位【{role}】（经验级别：{seniority}）生成深度面试与简历分析报告。
材料说明：{source_hint}

请严格按以下 JSON Schema 输出，确保所有字段完整且为合法 JSON：
{{
  "overview": {{
    "project_name": "项目/产物名称",
    "one_liner": "一句话精准概括项目定位与核心价值（35字以内）",
    "tech_or_skill_stack": ["识别出的核心技术栈/工具/方法论，最多8个"],
    "core_modules": [
      {{"name": "核心模块名称", "summary": "该模块职责与实现要点"}}
    ],
    "pitch_3min": "可直接背诵的 1~2 分钟第一人称项目口述介绍稿（背景、核心职责、技术/方案难点、结果）",
    "mermaid_diagram": "一段简洁合法的 Mermaid flowchart TD 代码（展示核心架构或业务流转，节点文字用双引号包裹，禁止特殊符号导致语法报错）"
  }},
  "resume": {{
    "role_title": "建议写在简历上的项目角色名称",
    "summary": "简明项目背景描述（2句话以内）",
    "star_bullets": [
      {{
        "tag": "亮点标签（如：架构设计 / 安全认证 / 业务闭环 / 性能优化）",
        "content": "符合 STAR 法则的简历条文，突出动作与结果，结合真实实现，量化处用 [X%] 标出"
      }}
    ],
    "markdown_ready": "可直接一键复制粘贴到简历中的完整 Markdown 段落"
  }},
  "questions": [
    {{
      "id": 1,
      "category": "核心方案 | 技术选型 | 场景压测 | 业务设计",
      "difficulty": "必考 | 进阶 | 高难",
      "topic": "对应上面 resume.star_bullets 中的亮点标签或核心技术栈（如：国际化工程化、性能优化、JWT 认证）",
      "question": "真实面试官拿着上面生成的简历会直接问出口的高频面试题（必须锚定简历里提到的技术/亮点，严禁上帝视角暴露源码里未写在简历上的细节）",
      "intent": "面试官问这道题背后真正想考察的能力",
      "sample_answer": "可直接开口回答的第一人称完整口述参考答案（150~240字，总-分结构，把源码里的真实实现细节自然融入回答中）",
      "answer_points": ["核心踩分点1", "核心踩分点2", "核心踩分点3"],
      "follow_ups": [
        "第1层真实连环追问",
        "第2层极端场景或架构演进追问"
      ]
    }}
  ],
  "risks": [
    {{
      "title": "项目真实存在的隐患/薄弱点（如并发安全、扩展性、逻辑漏洞）",
      "evidence": "在项目中的具体体现模块或场景",
      "interview_script": "面试官挑刺时可直接开口的高情商回应与二期优化演进话术"
    }}
  ]
}}

要求数量：
- core_modules：3~5 个
- star_bullets：4~5 条
- questions：{q_range} 道（根据项目复杂度充分覆盖核心模块与高频考点，绝不水题，也绝不问具体类名和接口参数）
- risks：3~4 个真实隐患与高情商话术

以下是脱敏后的项目/产物真实内容：
================ MATERIAL START ================
{context}
================ MATERIAL END ================
"""


def build_more_questions_prompt(
    context: str,
    role: str,
    seniority: str,
    existing_questions: List[str],
    count: int = 5,
    start_id: int = 1,
) -> str:
    existing_block = "\n".join(f"- {q}" for q in existing_questions) if existing_questions else "（无）"
    return f"""请基于以下真实项目材料，为目标岗位【{role}】（经验级别：{seniority}）再额外补充 {count} 道全新、不重复的高频深度面试题。

【已生成过的题目（严禁重复或换壳雷同）】：
{existing_block}

请从尚未深挖的简历亮点、技术栈底层原理、线上故障排查、性能/安全边界、架构权衡等新角度出题，同样严格遵守“面试官只看过简历、未看过源码，严禁上帝视角暴露代码里的小细节或具体类名/参数名”的铁律。

严格按以下 JSON Schema 输出（id 从 {start_id} 开始递增）：
{{
  "questions": [
    {{
      "id": {start_id},
      "category": "核心方案 | 技术选型 | 场景压测 | 业务设计",
      "difficulty": "必考 | 进阶 | 高难",
      "topic": "考察的核心主题",
      "question": "真实面试官会直接问出口的高频面试题",
      "intent": "考察意图",
      "sample_answer": "可直接开口回答的第一人称完整口述参考答案（150~240字）",
      "answer_points": ["核心踩分点1", "核心踩分点2", "核心踩分点3"],
      "follow_ups": ["第1层连环追问", "第2层连环追问"]
    }}
  ]
}}

项目真实材料：
================ MATERIAL START ================
{context}
================ MATERIAL END ================
"""
