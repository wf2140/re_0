# -*- coding: utf-8 -*-
"""SQL 执行原语：把一段可能含多条语句的 SQL 逐条跑出来。"""
from sqlalchemy import text

from .models import ResultSet


def split_sql(sql: str) -> list[str]:
    """按分号切分多语句；空段丢弃。"""
    return [s.strip() for s in (sql or "").split(";") if s.strip()]


async def run_sql(conn, sql: str) -> list[ResultSet]:
    """逐条执行，单条失败不影响其余语句，失败信息记在 error 里。"""
    out: list[ResultSet] = []
    for stmt in split_sql(sql):
        try:
            res = await conn.execute(text(stmt))
            out.append(ResultSet(ok=True, cols=list(res.keys()), rows=res.fetchall()))
        except Exception as e:  # noqa: BLE001 - 评估场景要收集所有错误，不能中断
            out.append(ResultSet(ok=False, error=f"{type(e).__name__}: {e}"))
    return out
