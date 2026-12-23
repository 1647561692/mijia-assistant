"""应用日志配置：控制台 + 滚动文件，并过滤常见凭证字段。"""

from __future__ import annotations

import logging
import re
import sys
from logging.handlers import RotatingFileHandler

from .paths import LOG_PATH

_REDACT_PATTERNS = [
    re.compile(r"(?i)(serviceToken|passToken|ssecurity|psecurity|signature|nonce)([=:]\s*)([^&\s\"',}]+)"),
    re.compile(r"(?i)(Cookie\s*:\s*)([^\n]+)"),
]


class RedactingFilter(logging.Filter):
    def filter(self, record: logging.LogRecord) -> bool:
        if isinstance(record.msg, str):
            record.msg = redact(record.msg)
        if record.args:
            if isinstance(record.args, dict):
                record.args = {
                    key: "***" if _is_sensitive_key(key) else value
                    for key, value in record.args.items()
                }
            else:
                record.args = tuple(redact(str(arg)) for arg in record.args)
        return True


def _is_sensitive_key(key: str) -> bool:
    return key.lower() in {
        "servicetoken",
        "passtoken",
        "ssecurity",
        "psecurity",
        "signature",
        "cookie",
        "authorization",
    }


def redact(text: str) -> str:
    result = text
    for pattern in _REDACT_PATTERNS:
        result = pattern.sub(r"\1\2***", result)
    return result


def setup_logging(level: int = logging.INFO) -> None:
    root = logging.getLogger()
    if getattr(root, "_mijia_assistant_configured", False):
        return

    root.setLevel(level)
    formatter = logging.Formatter(
        "%(asctime)s | %(levelname)s | %(name)s | %(message)s",
        datefmt="%Y-%m-%d %H:%M:%S",
    )

    file_handler = RotatingFileHandler(
        LOG_PATH,
        maxBytes=1_000_000,
        backupCount=3,
        encoding="utf-8",
    )
    file_handler.setFormatter(formatter)
    file_handler.addFilter(RedactingFilter())

    root.addHandler(file_handler)

    if sys.stderr is not None:
        console_handler = logging.StreamHandler()
        console_handler.setFormatter(formatter)
        console_handler.addFilter(RedactingFilter())
        root.addHandler(console_handler)

    # 第三方库默认 INFO 即可；避免 DEBUG 打印完整认证响应。
    logging.getLogger("mijiaAPI").setLevel(logging.INFO)
    root._mijia_assistant_configured = True  # type: ignore[attr-defined]


def get_logger(name: str) -> logging.Logger:
    return logging.getLogger(name)
