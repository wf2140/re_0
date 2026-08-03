# nodes_execute.py 执行sql
from state import AgentState
from sqlalchemy import text
from loguru import logger
from services.database import engine
from services.cache import set_cached_result

_FORBIDDEN_KEYWORDS = ["DROP", "DELETE", "INSERT", "UPDATE", "ALTER", "TRUNCATE", "CREATE"]
def _is_sql_safe(sql:str)->bool:
    """检查 SQL 是否包含危险操作"""
    sql_upper = sql.upper()
    return not any(kw in sql_upper for kw in _FORBIDDEN_KEYWORDS)

async def execute_sql(state: AgentState)->dict:
    sql = state["sql"].strip()
    logger.info(f"[execute_sql] 入口 | sql={sql[:50]}...")

    # 代码层安全检查
    # 硬拦截 PROP/DELETE/INSERT/等危险关键词
    if not _is_sql_safe(sql):
        logger.warning(f"[execute_sql] 拦截危险 SQL: {sql[:50]}")
        return {"query_result": "", "error": "SQL 包含禁止操作，已拦截"}

    try:
        async with engine.connect() as conn:
            result = await conn.execute(text(sql))
            rows = result.fetchall()
            logger.info(f"[execute_sql] 执行成功 | 返回 {len(rows)} 行")

            await set_cached_result(state["question"],{"sql": sql})
            return {"query_result": str(rows), "error": ""}
    except Exception as e:
        logger.error(f"[execute_sql] 执行失败: {e}")
        return {"query_result": "", "error": str(e)}
