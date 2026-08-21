# nodes_execute.py 执行sql
from state import AgentState
from sqlalchemy import text
import re
from loguru import logger
from services.database import engine
from services.cache import set_cached_result
from services.table_schema import SENSITIVE_FIELDS

_FORBIDDEN_KEYWORDS = ["DROP", "DELETE", "INSERT", "UPDATE", "ALTER", "TRUNCATE", "CREATE"]
def _is_sql_safe(sql:str)->bool:
    """检查 SQL 是否包含危险操作"""
    sql_upper = sql.upper()
    return not any(kw in sql_upper for kw in _FORBIDDEN_KEYWORDS)

def _contains_select_star(sql: str) -> bool:
    """检查 SQL 是否包含 SELECT *，防止绕过敏感字段过滤"""
    # 忽略大小写，且允许 SELECT 和 * 之间有多个空格
    return bool(re.search(r"SELECT\s+\*", sql, re.IGNORECASE))

def _split_sql_statements(sql_text:str)->list[str]:
    """将包含多条 SQL 的文本按分号拆分为独立语句，忽略空白"""
    statements = [s.strip() for s in sql_text.split(";") if s.strip()]
    return statements

async def execute_sql(state: AgentState)->dict:
    sql_text = state["sql"].strip()
    logger.info(f"[execute_sql] 入口 | sql={sql_text[:50]}...")

    statements = _split_sql_statements(sql_text)
    if not statements:
        logger.warning("[execute_sql] 没有有效的 SQL 语句")
        return {"query_result": "", "error": "没有可执行的 SQL 语句"}
    # 代码层安全检查
    # 硬拦截 PROP/DELETE/INSERT/等危险关键词
    for i,stmt in enumerate(statements):
        if not _is_sql_safe(stmt):
            logger.warning(f"[execute_sql] 拦截危险 SQL: {stmt[:50]}")
            return {"query_result": "", "error": "SQL 包含禁止操作，已拦截"}
        if _contains_select_star(stmt):
            logger.warning(f"[execute_sql] 拦截 SELECT *: {stmt[:50]}")
            return {"query_result": "", "error": "禁止使用 SELECT *，请显式指定需要的字段名"}
    all_results = []
    try:
        async with engine.connect() as conn:
            for i,stmt in enumerate(statements,1):
                result = await conn.execute(text(stmt))
                rows = result.fetchall()
                logger.info(f"[execute_sql] 第{i}条，执行成功 | 返回 {len(rows)} 行 | rows={rows}")
                if rows:
                    # 获取返回结果的列名，过滤敏感字段
                    columns = list(result.keys())
                    safe_columns = [c for c in columns if c.lower() not in SENSITIVE_FIELDS]
                    # 只保留安全列，去掉敏感列
                    filtered_rows = []
                    for row in rows:
                        # Row 转成 dict 再过滤，最后转成字符串
                        row_dict = dict(zip(columns, row))
                        safe_row = {k: row_dict[k] for k in safe_columns}
                        filtered_rows.append(safe_row)
                    all_results.append(f"查询{i}结果：{filtered_rows}")
                else:
                    all_results.append(f"查询{i}结果: 无数据")

        final_result = "\n".join(all_results)
        await set_cached_result(state["question"],{"sql": sql_text})
        return {"query_result": final_result, "error": ""}
    except Exception as e:
        logger.error(f"[execute_sql] 执行失败: {e}")
        return {"query_result": "", "error": str(e)}
