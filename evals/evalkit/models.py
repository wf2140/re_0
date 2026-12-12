# -*- coding: utf-8 -*-
"""评估通用数据结构：只放数据，不放逻辑。"""
from dataclasses import dataclass, field


@dataclass
class ResultSet:
    """一条 SQL 语句的执行结果。"""

    ok: bool
    cols: list = field(default_factory=list)
    rows: list = field(default_factory=list)
    error: str = ""

    def col(self, keyword: str | None = None) -> int:
        """按字段名里的关键字定位列；keyword 为 None 时取最后一列。"""
        if keyword is None:
            return max(len(self.cols) - 1, 0)
        for i, c in enumerate(self.cols):
            if keyword.lower() in str(c).lower():
                return i
        return max(len(self.cols) - 1, 0)

    def first_row(self) -> tuple:
        return self.rows[0] if self.rows else ()


@dataclass
class ItemVerdict:
    """单道题的判定结论。"""

    qid: str
    question: str
    passed: bool
    detail: str
    structure: dict
    sql: str
    elapsed_s: float

    def to_dict(self) -> dict:
        return {
            "id": self.qid,
            "q": self.question,
            "pass": self.passed,
            "detail": self.detail,
            "struct": self.structure,
            "sql": self.sql,
            "elapsed_s": self.elapsed_s,
        }
