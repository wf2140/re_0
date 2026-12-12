# -*- coding: utf-8 -*-
"""评估包：可复用的 Agent 判分内核。

结构：
    evalkit/   判分内核（与组别无关）
    b_group/   B 组题目、跑题脚本、判分声明、冻结标准答案
    out/       原始记录与判分结果（git 忽略）
"""
from . import evalkit

__all__ = ["evalkit"]
