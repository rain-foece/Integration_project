# 应用配置模块，从环境变量读取配置项

import os
import sys
from pathlib import Path
from typing import Literal
from pydantic import ConfigDict, Field, field_validator, model_validator
from pydantic_settings import BaseSettings

from server.runtime_paths import get_data_dir


# 应用配置类，所有配置项均可通过环境变量覆盖
class Settings(BaseSettings):

    # 应用基础配置
    APP_NAME: str = "Forensics Tool Integration Platform"
    APP_VERSION: str = "3.0.0"
    APP_ENV: str = "development"
    DEBUG: bool = True

    # 数据库配置
    # SQLite 数据库文件；开发模式在项目根目录，打包模式在用户本地数据目录
    DB_PATH: str = str(get_data_dir() / "forensics.db")
    DATABASE_URL: str = ""

    # 切换 PostgreSQL 时使用：
    # DATABASE_URL: str = "postgresql+asyncpg://user:password@localhost:5432/forensics"

    DB_ECHO: bool = False
    DB_POOL_SIZE: int = 5
    DB_MAX_OVERFLOW: int = 10

    # 文件存储配置
    # 证据文件存储根目录
    STORAGE_ROOT: str = str(get_data_dir() / "storage")
    # 子目录
    EVIDENCE_DIR: str = "evidences"
    REPORT_DIR: str = "reports"
    TEMP_DIR: str = "temp"

    # 单文件上传大小限制（字节），默认 500MB
    MAX_UPLOAD_SIZE: int = 500 * 1024 * 1024

    # 允许上传的文件类型
    ALLOWED_EXTENSIONS: list[str] = [
        ".raw", ".dd", ".img", ".e01", ".ex01", ".aff", ".vmdk",
        ".vhd", ".vhdx", ".zip", ".tar", ".gz", ".7z",
        ".txt", ".csv", ".json", ".xml", ".log", ".pcap", ".pcapng",
        ".pdf", ".doc", ".docx", ".xls", ".xlsx",
        ".jpg", ".jpeg", ".png", ".gif", ".bmp",
        ".exe", ".dll", ".sys", ".elf", ".macho",
    ]

    # API 配置
    API_V1_PREFIX: str = "/api/v1"

    # CORS 允许的来源
    CORS_ORIGINS: list[str] = [
        "http://localhost:3000",
        "http://localhost:5173",
        "http://127.0.0.1:3000",
        "http://127.0.0.1:5173",
    ]

    # 日志配置
    # 日志级别: DEBUG, INFO, WARNING, ERROR, CRITICAL
    LOG_LEVEL: str = "INFO"
    LOG_DIR: str = "logs"
    LOG_FORMAT: str = "%(asctime)s | %(levelname)-8s | %(name)s | %(message)s"
    LOG_DATE_FORMAT: str = "%Y-%m-%d %H:%M:%S"

    # 运行模式仅用于部署标识，任何模式都必须认证
    RUN_MODE: Literal["desktop", "web"] = "web"
    # 必须通过环境变量或本地启动器注入，禁止使用默认密钥
    JWT_SECRET: str = ""
    DESKTOP_SETUP_TOKEN: str = ""
    JWT_ALGORITHM: str = "HS256"
    JWT_EXPIRE_HOURS: int = 24
    TRUST_PROXY_HEADERS: bool = False
    TRUSTED_PROXY_COUNT: int = Field(default=1, ge=1, le=10)
    TSA_URL: str = ""
    TSA_TIMEOUT: float = Field(default=5.0, ge=0.1, le=60)
    TSA_CA_CERT: str = ""

    @field_validator("JWT_SECRET")
    @classmethod
    def validate_jwt_secret(cls, value: str) -> str:
        weak_values = {
            "change-me-in-production-use-a-random-string",
            "change-this-to-a-random-string-in-production",
            "secret", "test", "development",
        }
        if len(value) < 32 or value.lower() in weak_values:
            raise ValueError("JWT_SECRET 必须是至少 32 字符的非默认随机密钥")
        return value

    @model_validator(mode="after")
    def validate_proxy_config(self):
        if self.TRUST_PROXY_HEADERS and self.RUN_MODE == "desktop":
            raise ValueError("桌面直连模式不应信任代理头")
        return self

    model_config = ConfigDict(
        env_file=None if getattr(sys, "frozen", False) else ".env",
        env_file_encoding="utf-8",
        case_sensitive=True,
    )


# 全局配置单例
settings = Settings()
if getattr(sys, "frozen", False) and settings.RUN_MODE == "desktop":
    settings.DATABASE_URL = f"sqlite+aiosqlite:///{settings.DB_PATH}"
elif not settings.DATABASE_URL:
    settings.DATABASE_URL = f"sqlite+aiosqlite:///{settings.DB_PATH}"


# 获取存储目录路径字典，并确保目录存在
def get_storage_paths() -> dict:
    base = Path(settings.STORAGE_ROOT)
    paths = {
        "evidence": base / settings.EVIDENCE_DIR,
        "report": base / settings.REPORT_DIR,
        "temp": base / settings.TEMP_DIR,
        "incoming": base / "incoming",
    }
    for p in paths.values():
        p.mkdir(parents=True, exist_ok=True)
    return paths
