"""本机 SQLite 状态库：迁移建表与全部 SQL 访问入口。"""

from __future__ import annotations

from .dao import Dao
from .schema import SCHEMA_VERSION, TABLES, connect, migrate

__all__ = ["SCHEMA_VERSION", "TABLES", "Dao", "connect", "migrate"]
