# -*- coding: utf-8 -*-
"""evalkit 判定原语的单元测试：不连数据库，纯内存验证比法是否正确。

运行：.venv/Scripts/python.exe -m pytest tests/test_evalkit_checks.py -q
"""
import sys
from pathlib import Path

PROJECT_ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(PROJECT_ROOT))

from evals.evalkit import checks as C  # noqa: E402
from evals.evalkit.models import ResultSet  # noqa: E402
from evals.evalkit.runner import _precheck  # noqa: E402


def _one(v, col="total_sales"):
    return [ResultSet(ok=True, cols=[col], rows=[(v,)])]


# ---------- scalar ----------

def test_scalar_浮点容差内通过():
    ok, _ = C.scalar(("value",), cast=float, tol=0.01, fmt="{:,.2f}")(
        _one(11389115.7205), {"value": 11389115.72}
    )
    assert ok


def test_scalar_超出容差不通过():
    # 注意：不要拿「恰好差 0.01」当反例。浮点表示下 11389115.73-11389115.72
    # 可能是 0.0099999...，abs(diff) < 0.01 会意外成立。容差测试要留足距离。
    ok, detail = C.scalar(("value",), cast=float, tol=0.01)(
        _one(11389116.00), {"value": 11389115.72}
    )
    assert not ok
    assert "vs" in detail


def test_scalar_整数严格相等():
    ok, _ = C.scalar(("value",), cast=int)(_one(5198), {"value": 5198})
    assert ok
    ok, _ = C.scalar(("value",), cast=int)(_one(5199), {"value": 5198})
    assert not ok


def test_scalar_空结果集不崩():
    ok, detail = C.scalar(("value",), cast=float)([ResultSet(ok=True, cols=[], rows=[])], {"value": 1})
    assert not ok and detail == "结果为空"


# ---------- name_value：同名不同商品 ----------

def test_name_value_同名但数值不同判错():
    """product_name 不唯一：名称对上了，数值不对，必须判错。"""
    sets = [ResultSet(ok=True, cols=["product_name", "total_sales"], rows=[("HP Spectre 9代", 2693.47)])]
    ok, _ = C.name_value(("top1",))(sets, {"top1": {"name": "HP Spectre 9代", "value": 3316.55}})
    assert not ok


def test_name_value_名称与数值都对才通过():
    sets = [ResultSet(ok=True, cols=["product_name", "total_sales"], rows=[("iPhone 15 4代", 130579.7220)])]
    ok, _ = C.name_value(("top1",))(sets, {"top1": {"name": "iPhone 15 4代", "value": 130579.72}})
    assert ok


# ---------- rows_sum ----------

def test_rows_sum_行数与合计都对通过():
    sets = [ResultSet(ok=True, cols=["product_id", "stock"], rows=[(1, 100), (2, 200)])]
    ok, detail = C.rows_sum(col="stock", cast=int, sum_tol=None)(sets, {"count": 2, "stock_sum": 300})
    assert ok and detail == "2 行/合计 300 vs 2 行/合计 300"


def test_rows_sum_行数对但合计不对判错():
    sets = [ResultSet(ok=True, cols=["product_id", "stock"], rows=[(1, 100), (2, 200)])]
    ok, _ = C.rows_sum(col="stock", cast=int, sum_tol=None)(sets, {"count": 2, "stock_sum": 301})
    assert not ok


def test_rows_sum_逐日题只给一个总数要判错():
    """B12 的典型错误：返回 1 行 1 列的总数，冒充 30 天明细。"""
    sets = [ResultSet(ok=True, cols=["total"], rows=[(11389115.72,)])]
    ok, detail = C.rows_sum("rows", "total", cast=float, sum_tol=0.01, reject_single_value=True)(
        sets, {"rows": 30, "total": 11389115.72}
    )
    assert not ok and detail == "返回了单值而不是逐日明细"


# ---------- mapping ----------

def test_mapping_整体相等才通过():
    sets = [ResultSet(ok=True, cols=["order_status", "c"], rows=[("已完成", 884), ("已取消", 835)])]
    ok, _ = C.mapping("by_status")(sets, {"by_status": {"已完成": 884, "已取消": 835}, "total": 1719})
    assert ok


def test_mapping_少一个状态判错():
    sets = [ResultSet(ok=True, cols=["order_status", "c"], rows=[("已完成", 884)])]
    ok, _ = C.mapping("by_status")(sets, {"by_status": {"已完成": 884, "已取消": 835}, "total": 1719})
    assert not ok


# ---------- multi_scalar ----------

def test_multi_scalar_三值全对通过():
    sets = [
        ResultSet(ok=True, cols=["s"], rows=[(11389115.72,)]),
        ResultSet(ok=True, cols=["q"], rows=[(5198,)]),
        ResultSet(ok=True, cols=["c"], rows=[(1739,)]),
    ]
    spec = [
        {"path": ("value", 0), "cast": float, "tol": 0.01, "fmt": "{:,.2f}"},
        {"path": ("value", 1), "cast": int},
        {"path": ("value", 2), "cast": int},
    ]
    ok, detail = C.multi_scalar(spec)(sets, {"value": [11389115.72, 5198, 1739]})
    assert ok
    assert detail == "11,389,115.72/5198/1739 vs 11,389,115.72/5198/1739"


def test_multi_scalar_结果集不足判错():
    sets = [ResultSet(ok=True, cols=["s"], rows=[(1,)])]
    spec = [
        {"path": ("value", 0), "cast": float, "tol": 0.01},
        {"path": ("value", 1), "cast": int},
        {"path": ("value", 2), "cast": int},
    ]
    ok, detail = C.multi_scalar(spec)(sets, {"value": [1, 2, 3]})
    assert not ok and detail == "只返回 1 个结果集"


# ---------- top_n（C 组备用） ----------

def test_top_n_有序一致通过():
    sets = [ResultSet(ok=True, cols=["name", "v"], rows=[("A", 10.0), ("B", 9.0)])]
    gold = {"top": [{"name": "A", "value": 10.0}, {"name": "B", "value": 9.0}]}
    ok, _ = C.top_n("top")(sets, gold)
    assert ok


def test_top_n_顺序反了在有要求时判错():
    sets = [ResultSet(ok=True, cols=["name", "v"], rows=[("B", 9.0), ("A", 10.0)])]
    gold = {"top": [{"name": "A", "value": 10.0}, {"name": "B", "value": 9.0}]}
    ok, _ = C.top_n("top", ordered=True)(sets, gold)
    assert not ok
    ok, _ = C.top_n("top", ordered=False)(sets, gold)
    assert ok


# ---------- 通用前置判断 ----------

def test_precheck_空SQL():
    ok, detail = _precheck("  ", [])
    assert not ok and detail == "SQL 为空"


def test_precheck_执行失败带原始报错():
    sets = [ResultSet(ok=False, error="ProgrammingError: 1064 ...")]
    ok, detail = _precheck("SELECT 1", sets)
    assert not ok and detail.startswith("SQL 执行失败：ProgrammingError")
