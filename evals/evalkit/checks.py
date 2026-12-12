# -*- coding: utf-8 -*-
"""判定原语：每个函数都是工厂，返回 check(result_sets, gold_item) -> (bool, detail)。

组别脚本只负责挑选原语、填参数，不写判定逻辑。
新增组别时如果缺某种比法，在这里加一个工厂即可，不要回到 if/elif。
"""
from .models import ResultSet

CheckResult = tuple[bool, str]


def _fail(msg: str) -> CheckResult:
    return False, msg


def _dig(item: dict, path: tuple):
    """按路径取标准答案里的值，例如 ("value", 0)。"""
    cur = item
    for k in path:
        if isinstance(cur, dict) and k in cur:
            cur = cur[k]
        elif isinstance(cur, (list, tuple)) and isinstance(k, int) and k < len(cur):
            cur = cur[k]
        else:
            return None
    return cur


def scalar(
    path: tuple,
    *,
    cast=float,
    tol: float | None = None,
    set_index: int = 0,
    fmt: str | None = None,
):
    """单个数值比对。

    path      标准答案里的取值路径，如 ("value",)
    cast      类型转换，float / int
    tol       容差；None 表示严格相等
    set_index 用第几个结果集（多语句 SQL 时指定）
    fmt       展示格式，如 "{:,.2f}"；None 表示原样 str
    """

    def _fmt(x) -> str:
        return fmt.format(x) if fmt else str(x)

    def check(sets: list[ResultSet], item: dict) -> CheckResult:
        target = _dig(item, path)
        rs = sets[set_index] if set_index < len(sets) else ResultSet(ok=False)
        row = rs.first_row()
        if not row:
            return _fail("结果为空")
        try:
            v = cast(row[0])
        except Exception as e:  # noqa: BLE001
            return _fail(f"取值失败：{type(e).__name__}: {e}")
        if tol is None:
            ok = v == target
        else:
            ok = v is not None and abs(v - target) < tol
        return ok, f"{_fmt(v)} vs {_fmt(target)}"

    return check


def multi_scalar(specs: list[dict]):
    """多个结果集逐个比对，detail 用 / 连接（B04 这种一问三值）。

    specs 每项：{"path": ("value", 0), "cast": float, "tol": 0.01, "fmt": "{:,.2f}"}
    """

    def check(sets: list[ResultSet], item: dict) -> CheckResult:
        if len(sets) < len(specs):
            return _fail(f"只返回 {len(sets)} 个结果集")
        vals, wants, ok = [], [], True
        for i, sp in enumerate(specs):
            row = sets[i].first_row()
            if not row:
                return _fail(f"第 {i + 1} 个结果集为空")
            cast = sp.get("cast", float)
            fmt = sp.get("fmt")
            try:
                v = cast(row[0])
            except Exception as e:  # noqa: BLE001
                return _fail(f"第 {i + 1} 个结果集取值失败：{type(e).__name__}: {e}")
            t = _dig(item, sp["path"])
            vals.append(fmt.format(v) if fmt else str(v))
            wants.append(fmt.format(t) if fmt else str(t))
            tol = sp.get("tol")
            if tol is None:
                ok = ok and (v == t)
            else:
                ok = ok and v is not None and abs(v - t) < tol
        return ok, "/".join(vals) + " vs " + "/".join(wants)

    return check


def name_value(path: tuple, *, value_index: int = -1, tol: float = 0.01):
    """名称 + 数值双匹配（防商品重名把两个 ID 误判成同一个）。"""

    def check(sets: list[ResultSet], item: dict) -> CheckResult:
        t = _dig(item, path)
        row = sets[0].first_row()
        if not row:
            return _fail("结果为空")
        name = str(row[0])
        try:
            val = float(row[value_index])
        except Exception:  # noqa: BLE001
            val = None
        ok = name == t["name"] and val is not None and abs(val - t["value"]) < tol
        return ok, f"{name} {val} vs {t['name']} {t['value']}"

    return check


def rows_sum(
    count_key: str = "count",
    sum_key: str = "stock_sum",
    *,
    col: str | None = None,
    cast=int,
    sum_tol: float | None = None,
    sum_fmt: str = ",",
    reject_single_value: bool = False,
):
    """行数 + 合计双校验（明细列表类与逐日序列类共用）。

    reject_single_value=True 时，若返回单结果集单列视为“给了个总数而不是明细”。
    """

    def check(sets: list[ResultSet], item: dict) -> CheckResult:
        rs = sets[0]
        if reject_single_value and len(rs.rows) == 1 and len(rs.cols) == 1:
            return _fail("返回了单值而不是逐日明细")
        if not rs.rows:
            return _fail("结果为空")
        idx = rs.col(col)
        n = len(rs.rows)
        try:
            total = sum(cast(r[idx]) for r in rs.rows)
        except Exception as e:  # noqa: BLE001
            return _fail(f"合计计算失败：{type(e).__name__}: {e}")
        target_count = _dig(item, (count_key,))
        target_sum = _dig(item, (sum_key,))
        if sum_tol is None:
            ok = n == target_count and total == target_sum
        else:
            ok = n == target_count and abs(total - target_sum) < sum_tol
        return ok, (
            f"{n} 行/合计 {total:{sum_fmt}} vs "
            f"{target_count} 行/合计 {target_sum:{sum_fmt}}"
        )

    return check


def mapping(gold_key: str = "by_status", *, total_key: str | None = "total", cast=int):
    """行转字典整体相等（如各订单状态笔数）。"""

    def check(sets: list[ResultSet], item: dict) -> CheckResult:
        rs = sets[0]
        if not rs.rows:
            return _fail("结果为空")
        try:
            got = {str(r[0]): cast(r[1]) for r in rs.rows}
        except Exception as e:  # noqa: BLE001
            return _fail(f"取值失败：{type(e).__name__}: {e}")
        target = _dig(item, (gold_key,))
        ok = got == target
        if total_key and total_key in item:
            return ok, f"合计 {sum(got.values())} vs {item[total_key]}"
        return ok, f"{len(got)} 组 vs {len(target or {})} 组"

    return check


def top_n(
    gold_key: str = "top",
    *,
    n: int | None = None,
    ordered: bool = True,
    tol: float = 0.01,
):
    """有序 Top-N 列表比对：行数 + 名称 + 数值（C 组排序类题目用）。

    标准答案形如 {"top": [{"name": "x", "value": 1.0}, ...]}
    """

    def check(sets: list[ResultSet], item: dict) -> CheckResult:
        rs = sets[0]
        rows = rs.rows
        target = _dig(item, (gold_key,)) or []
        if n is not None:
            target = target[:n]
        if len(rows) != len(target):
            return _fail(f"{len(rows)} 行 vs {len(target)} 行")
        got = [(str(r[0]), float(r[-1])) for r in rows]
        want = [(str(t["name"]), float(t["value"])) for t in target]
        if ordered:
            ok = all(g[0] == w[0] and abs(g[1] - w[1]) < tol for g, w in zip(got, want))
        else:
            ok = {g[0] for g in got} == {w[0] for w in want} and all(
                any(g[0] == w[0] and abs(g[1] - w[1]) < tol for g in got) for w in want
            )
        head = "｜".join(f"{a} {b:,.2f}" for a, b in got[:3])
        return ok, f"前{min(3, len(got))}: {head}（共 {len(got)} 行）"

    return check
