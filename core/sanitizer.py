# -*- coding: utf-8 -*-
import re
from typing import Tuple, Dict

# 敏感信息脱敏规则集（按精度排序）
SANITIZE_PATTERNS = [
    # 常见云厂商 / OpenAI / GitHub 密钥
    ("api_key", re.compile(r"\b(sk-[a-zA-Z0-9_-]{16,}|ghp_[a-zA-Z0-9]{20,}|AKIA[0-9A-Z]{16}|LTAI[a-zA-Z0-9]{12,})\b"), "[REDACTED_KEY]"),
    # 配置文件中的密码、密钥、Token 赋值（支持 = / : / JSON / YAML）
    ("secret_assign", re.compile(
        r"""((?:password|passwd|pwd|secret|api_key|apikey|access_key|secret_key|private_key|token|auth_token|jwt_secret)\s*[:=]\s*["']?)([^\s"',;}{]+)(["']?)""",
        re.IGNORECASE
    ), r"\1[REDACTED_SECRET]\3"),
    # 数据库连接串中的账号密码 jdbc / mysql / postgres / redis / mongodb
    ("db_uri", re.compile(r"(://[^:/\s@]+:)([^@/\s]+)(@)"), r"\1[REDACTED_PWD]\3"),
    # 中国大陆手机号
    ("phone", re.compile(r"(?<!\d)(1[3-9]\d)\d{4}(\d{4})(?!\d)"), r"\1****\2"),
    # 邮箱地址（保留域名以便识别，隐藏前缀）
    ("email", re.compile(r"\b([a-zA-Z0-9._%+-]{1,2})[a-zA-Z0-9._%+-]*(@[a-zA-Z0-9.-]+\.[a-zA-Z]{2,})\b"), r"\1***\2"),
    # 内网 IPv4 地址（192.168.x.x / 10.x.x.x / 172.16-31.x.x）
    ("private_ip", re.compile(r"\b(?:192\.168\.\d{1,3}\.\d{1,3}|10\.\d{1,3}\.\d{1,3}\.\d{1,3}|172\.(?:1[6-9]|2\d|3[01])\.\d{1,3}\.\d{1,3})\b"), "[INTERNAL_IP]"),
]


def sanitize_text(text: str) -> Tuple[str, Dict[str, int]]:
    """
    对文本执行自动隐私脱敏，返回 (脱敏后的文本, 各类脱敏命中统计)。
    """
    if not text:
        return "", {}

    stats: Dict[str, int] = {}
    cleaned = text
    for name, pattern, replacement in SANITIZE_PATTERNS:
        cleaned, count = pattern.subn(replacement, cleaned)
        if count > 0:
            stats[name] = stats.get(name, 0) + count

    return cleaned, stats
