import os
from pathlib import Path
from pydantic_settings import BaseSettings,SettingsConfigDict
PROJECK_ROOT = Path(__file__).parent
class Settings(BaseSettings):
    """应用配置类 。env里的变量对应一个属性"""
    # Mysql数据库
    db_host: str = "localhost"
    db_port: int = 3306
    db_user: str = "root"
    db_password: str = ""
    db_name: str = "analytics"

    # 表结构白名单
    allowed_tables: str = ""

    # Redis缓存
    redis_host: str = "localhost"
    redis_port: int = 6379
    redis_password: str = ""

    # LLM
    qwen_api_key: str = ""
    qwen_model: str = "qwen-plus-2025-07-14"
    llm_temperature: float = 0.0
    qwen_base_url: str = ""

    # 对话记忆保留轮数（防止prompt过长）
    max_history_turns: int = 10

    model_config = SettingsConfigDict(
        env_file=str(PROJECK_ROOT / ".env"),
        env_file_encoding="utf-8"
    )

# 整个项目共享一个配置对象
settings = Settings()