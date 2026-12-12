# -*- coding: utf-8 -*-
"""评估工具包：把判分逻辑与组别数据解耦。

用法（组别脚本里）：
    from evalkit import checks as C
    from evalkit.runner import score_group

    CHECKS = {"B01": C.scalar(("value",), cast=float, tol=0.01, fmt="{:,.2f}")}
    await score_group(raw_path=..., gold_path=..., checks=CHECKS, conn=conn)
"""
from . import checks, db, models, runner
from .models import ItemVerdict, ResultSet
from .runner import DEFAULT_STRUCTURE_RULES, score_group

__all__ = [
    "checks",
    "db",
    "models",
    "runner",
    "ResultSet",
    "ItemVerdict",
    "score_group",
    "DEFAULT_STRUCTURE_RULES",
]
