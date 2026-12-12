# nodes_execute.py 执行sql
from state import AgentState
from sqlalchemy import text
import re
from loguru import logger
from services.database import engine
from services.cache import set_cached_result
from services.table_schema import is_sensitive_field
from services.sql_sanitizer import strip_code_fence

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

def _is_metadata_columns_query(sql: str) -> bool:
    """判断是否为 DESCRIBE / DESC / SHOW COLUMNS 这类「列出字段」的元数据查询。

    注意：只识别这几个入口，不代表覆盖所有数据库元数据查询。
    未覆盖：SHOW CREATE TABLE、INFORMATION_SCHEMA、SHOW INDEX 等。
    """
    sql = sql.strip()
    patterns = [
        r"^DESCRIBE\b",
        r"^DESC\b",
        r"^SHOW\s+(?:FULL\s+)?COLUMNS\s+(?:FROM|IN)\b",
    ]
    return any(re.match(pattern, sql, re.IGNORECASE) for pattern in patterns)

async def execute_sql(state: AgentState)->dict:
    # 兜底再清洗一次：缓存里可能存有历史遗留的带围栏 SQL
    sql_text = strip_code_fence(state["sql"])
    logger.info(f"[execute_sql] 入口 | sql={sql_text[:50]}...")

    statements = _split_sql_statements(sql_text)
    if not statements:
        logger.warning("[execute_sql] 没有有效的 SQL 语句")
        return {"query_result": "", "error": "没有可执行的 SQL 语句"}
    # 代码层安全检查
    # 硬拦截 DROP/DELETE/INSERT 等危险关键词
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
                columns = list(result.keys())
                filtered_rows = []

                if _is_metadata_columns_query(stmt):
                    # 元数据查询：过滤 Field 列里命中敏感字段的整行
                    field_column = next(
                        (c for c in columns if c.lower() == "field"),
                        None,
                    )
                    if field_column is None:
                        logger.warning(f"[execute_sql] 第{i}条元数据查询未找到 Field 列，已拒绝返回")
                        return {"query_result": "", "error": "元数据查询结果格式异常，已拒绝返回"}

                    field_index = columns.index(field_column)
                    for row in rows:
                        if not is_sensitive_field(str(row[field_index])):
                            filtered_rows.append(dict(zip(columns, row)))
                    logger.info(
                        f"[execute_sql] 第{i}条元数据查询成功 | "
                        f"原始行数={len(rows)} | 过滤行数={len(rows)-len(filtered_rows)}"
                    )
                else:
                    # 普通查询：保持原有「按结果列名过滤」的逻辑
                    safe_columns = [c for c in columns if not is_sensitive_field(c)]
                    for row in rows:
                        row_dict = dict(zip(columns, row))
                        filtered_rows.append({k: row_dict[k] for k in safe_columns})
                    logger.info(
                        f"[execute_sql] 第{i}条普通查询成功 | 返回行数={len(filtered_rows)}"
                    )

                if filtered_rows:
                    all_results.append(f"查询{i}结果：{filtered_rows}")
                else:
                    all_results.append(f"查询{i}结果: 无数据")

        final_result = "\n".join(all_results)
        await set_cached_result(state["question"],{"sql": sql_text})
        return {"query_result": final_result, "error": ""}
    except Exception as e:
        logger.error(f"[execute_sql] 执行失败: {e}")
        return {"query_result": "", "error": str(e)}
