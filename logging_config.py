import sys
from pathlib import Path
from loguru import logger

PROJECT_ROOT = Path(__file__).parent
# DEBUG < INFO < SUCCESS < WARNING < ERROR < CRITICAL
# 移除loguru默认的handler
logger.remove()

# 终端输出
logger.add(
    sys.stdout,
    level="DEBUG",
    format=(
        "<green>{time:HH:mm:ss}</green> | "
        "<level>{level:<8}</level> | "
        "<cyan>{file.path}</cyan>:<cyan>{line}</cyan>"
        "<level>{message}</level>"
    ),
    colorize=True,
)
logger.add(
    PROJECT_ROOT/"logs"/"app_{time:YYYY-MM-DD}.log",
    level="DEBUG",
    rotation="00:00",
    retention="7 days",
    encoding="utf-8",
    format="{time:YYYY-MM-DD HH:mm:ss.SSS} | {level: <8} | {file.path}:{line} | {message}",
)
logger.add(
    PROJECT_ROOT/"logs"/"error_{time:YYYY-MM-DD}.log",
    level="ERROR",
    rotation="00:00",
    retention="30 days",
    encoding="utf-8",
    format="{time:YYYY-MM-DD HH:mm:ss.SSS} | {level: <8} | {file.path}:{line} | {message}",
)