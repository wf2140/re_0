# -*- coding: utf-8 -*-
"""组别判分执行器：读 raw + gold → 逐题执行 SQL → 跑判定 → 汇总 → 落盘。

组别脚本只需要提供三样东西：
1. 待判文件路径（必须显式传，禁止默认值）
2. 标准答案路径
3. checks 字典 {题号: check 函数}
"""
import json
import re
from pathlib import Path

from loguru import logger

from .db import run_sql
from .models import ItemVerdict, ResultSet

# 默认结构检查规则：(JSON 键名, 终端显示名, 判断函数)
#
# 键名是明细文件对外的契约，一旦定下不要改；显示名只影响终端可读性。
# 新组别口径不同就自己传一份，别改这里。
DEFAULT_STRUCTURE_RULES = [
    ("upper_bound", "上界", lambda s: bool(re.search(r"<\s*CURDATE\(\)", s, re.I))),
    ("interval30", "INTERVAL30", lambda s: bool(re.search(r"INTERVAL\s+30\s+DAY", s, re.I))),
    ("discount", "折扣", lambda s: "discount_rate" in s),
    ("o_price", "o.price", lambda s: bool(re.search(r"`?o`?\.`?price`?", s, re.I))),
    ("group_by_id", "按ID分组", lambda s: bool(re.search(r"GROUP\s+BY[^;]*product_id", s, re.I))),
    ("status_filter", "状态过滤", lambda s: "order_status IN" in s.replace("`", "")),
    ("has_limit", "LIMIT", lambda s: bool(re.search(r"\bLIMIT\b", s, re.I))),
]


def _raw_base_date(raw: dict) -> str | None:
    """从原始记录的起始时间推出它跑在哪一天。"""
    started = (raw.get("meta") or {}).get("started_at") or ""
    return started[:10] or None


def check_base_date(raw: dict, gold: dict, *, strict: bool = True) -> None:
    """基准日守卫：跨天判分结论不可比，必须当场报错而不是静默算出一个错分。

    gold 是用 CURDATE() 现算的，换一天同一套 SQL 的「标准答案」就变了
    （实测 12-11 → 12-12 差 2%）。所以判分前先对齐基准日。
    """
    if not strict:
        return
    gold_date = (gold.get("meta") or {}).get("base_date")
    raw_date = _raw_base_date(raw)
    if not gold_date or not raw_date:
        return
    if raw_date != gold_date:
        raise ValueError(
            f"基准日不一致：原始记录跑在 {raw_date}，标准答案基准日是 {gold_date}。"
            "跨天判分结论不可比 —— 请用当日重新生成的 gold，"
            "或确认无误后显式传 strict_base_date=False。"
        )


def _precheck(sql: str, sets: list[ResultSet]) -> tuple[bool, str] | None:
    """通用前置判断：空 SQL、执行失败、执行异常。

    返回 None 表示可以继续逐题判定。
    """
    if not sql.strip():
        return False, "SQL 为空"
    bad = next((s for s in sets if not s.ok), None)
    if bad is not None:
        return False, "SQL 执行失败：" + bad.error
    if not sets:
        return False, "没有任何结果集"
    return None


async def score_group(
    *,
    raw_path: Path | str,
    gold_path: Path | str,
    checks: dict,
    conn,
    structure_rules: list | None = None,
    expected_intent: str = "data_query",
    out_path: Path | str | None = None,
    strict_base_date: bool = True,
    quiet: bool = False,
) -> dict:
    """对一个组别的原始结果判分，返回汇总字典。

    out_path 不传时按输入文件名派生：b_group_raw_r4.json → score_b_group_raw_r4.json
    """
    raw_path = Path(raw_path)
    gold_path = Path(gold_path)
    raw = json.loads(raw_path.read_text(encoding="utf-8"))
    gold = json.loads(gold_path.read_text(encoding="utf-8"))
    check_base_date(raw, gold, strict=strict_base_date)
    items = gold.get("items", {})
    meta = gold.get("meta", {})
    rules = structure_rules if structure_rules is not None else DEFAULT_STRUCTURE_RULES

    if not quiet:
        if meta:
            print(
                f"基准日 {meta.get('base_date')}｜"
                f"窗口 {meta.get('window_start')} ~ {meta.get('window_end')}"
            )
        print("=" * 100)

    verdicts: list[ItemVerdict] = []
    for rec in raw.get("results", []):
        qid = rec["id"]
        sql = rec.get("sql") or ""
        sets = await run_sql(conn, sql)
        structure = {"intent_ok": rec.get("intent") == expected_intent}
        for key, _label, fn in rules:
            structure[key] = bool(fn(sql))

        pre = _precheck(sql, sets)
        if pre is not None:
            ok, detail = pre
        else:
            check = checks.get(qid)
            if check is None:
                ok, detail = False, "未定义判定规则"
            else:
                # 单题判定异常不得中断整轮：记一条异常，其余题照常出分
                try:
                    ok, detail = check(sets, items.get(qid, {}))
                except Exception as e:  # noqa: BLE001
                    logger.warning(f"[{qid}] 判定异常：{type(e).__name__}: {e}")
                    ok, detail = False, f"判定异常：{type(e).__name__}: {e}"

        verdicts.append(
            ItemVerdict(
                qid=qid,
                question=rec.get("question", ""),
                passed=bool(ok),
                detail=detail,
                structure=structure,
                sql=sql,
                elapsed_s=rec.get("elapsed_s", 0),
            )
        )

        if not quiet:
            print(f"{'✓' if ok else '✗'} {qid}  {detail}")
            print("    结构: " + " ".join(f"{label}={structure[key]}" for key, label, _fn in rules))

    total = len(verdicts)
    passed = sum(1 for v in verdicts if v.passed)
    intent_ok = sum(1 for v in verdicts if v.structure.get("intent_ok"))
    if not quiet:
        print("\n" + "=" * 100)
        print(f"业务结果正确：{passed} / {total}")
        print(f"意图 {expected_intent}：{intent_ok} / {total}")

    # 输出名跟随输入名，杜绝多轮判分互相覆盖
    out_path = Path(out_path) if out_path else raw_path.with_name(f"score_{raw_path.stem}.json")
    out_path.write_text(
        json.dumps([v.to_dict() for v in verdicts], ensure_ascii=False, indent=2),
        encoding="utf-8",
    )
    if not quiet:
        print(f"判分明细：{out_path}")

    return {
        "raw": str(raw_path),
        "score": str(out_path),
        "total": total,
        "passed": passed,
        "intent_ok": intent_ok,
        "failed_ids": [v.qid for v in verdicts if not v.passed],
    }
