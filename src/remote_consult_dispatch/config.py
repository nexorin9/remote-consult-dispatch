"""环境变量配置面。

凭据只从环境变量读取；代码里没有 localhost / example 域默认值。
本地协议替身由测试脚本显式设置环境变量，不会成为产品默认路径。
"""

from __future__ import annotations

import os
from dataclasses import dataclass
from urllib.parse import urlparse

from .errors import CONFIG_MISSING, AppError

ENV_NAMES = (
    "TELECONSULT_BASE_URL",
    "TELECONSULT_API_TOKEN",
    "MODEL_BASE_URL",
    "MODEL_API_KEY",
    "MODEL_NAME",
    "MODEL_TIMEOUT",
)


@dataclass(frozen=True)
class Settings:
    teleconsult_base_url: str
    teleconsult_api_token: str
    model_base_url: str
    model_api_key: str
    model_name: str
    model_timeout: float

    def public_dict(self) -> dict:
        """不泄露 token 的配置摘要，可写日志。"""
        return {
            "teleconsult_base_url": self.teleconsult_base_url,
            "teleconsult_api_token": "***",
            "model_base_url": self.model_base_url,
            "model_api_key": "***",
            "model_name": self.model_name,
            "model_timeout": self.model_timeout,
        }


def _read(name: str, environ: dict[str, str]) -> str:
    value = (environ.get(name) or "").strip()
    if not value:
        raise AppError(CONFIG_MISSING, f"缺少环境变量 {name}，请检查 .env 或运行环境", {"name": name})
    return value


def load_settings(environ: dict[str, str] | None = None) -> Settings:
    """严格加载六个配置项；任一缺失立即报 CONFIG_MISSING。"""
    env = os.environ if environ is None else environ
    values = {name: _read(name, env) for name in ENV_NAMES}
    for name in ("TELECONSULT_BASE_URL", "MODEL_BASE_URL"):
        parsed = urlparse(values[name])
        if parsed.scheme not in {"http", "https"} or not parsed.netloc:
            raise AppError(
                CONFIG_MISSING,
                f"{name} 必须是完整的 http(s) 地址，不接受默认值或占位符",
                {"name": name, "value": values[name]},
            )
    try:
        timeout = float(values["MODEL_TIMEOUT"])
    except ValueError as exc:
        raise AppError(CONFIG_MISSING, "MODEL_TIMEOUT 必须是数字（秒）", {"name": "MODEL_TIMEOUT"}) from exc
    if timeout <= 0:
        raise AppError(CONFIG_MISSING, "MODEL_TIMEOUT 必须大于 0", {"name": "MODEL_TIMEOUT"})
    return Settings(
        teleconsult_base_url=values["TELECONSULT_BASE_URL"].rstrip("/"),
        teleconsult_api_token=values["TELECONSULT_API_TOKEN"],
        model_base_url=values["MODEL_BASE_URL"].rstrip("/"),
        model_api_key=values["MODEL_API_KEY"],
        model_name=values["MODEL_NAME"],
        model_timeout=timeout,
    )


def load_settings_relaxed(environ: dict[str, str] | None = None) -> Settings | None:
    """给 plan / stats / 离线界面使用：配置不全时返回 None，不阻断只读功能。"""
    try:
        return load_settings(environ)
    except AppError:
        return None


__all__ = ["ENV_NAMES", "Settings", "load_settings", "load_settings_relaxed"]
