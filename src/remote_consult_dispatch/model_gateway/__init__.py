"""模型网关：OpenAI-compatible 单一入口、结构化校验、退避与审计元数据。"""

from __future__ import annotations

from .gateway import COMPLETIONS_PATH, ClassificationResult, ModelGateway
from .metadata import build_metadata
from .prompts import build_prompt
from .retry import with_retry
from .schema import ValidationResult, validate_payload

__all__ = [
    "ModelGateway",
    "ClassificationResult",
    "COMPLETIONS_PATH",
    "validate_payload",
    "ValidationResult",
    "with_retry",
    "build_metadata",
    "build_prompt",
]
