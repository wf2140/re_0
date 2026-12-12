# -*- coding: utf-8 -*-
"""B 组判分：只声明 12 道题「怎么算对」，执行交给 evalkit。

用法：
    .venv/Scripts/python.exe -m evals.b_group.score <raw 文件名或路径> [输出路径]

不传参数时判 evals/out/b_group_raw.json。
标准答案默认用冻结快照 gold_frozen_2026-12-12.json，保证历史结论可复现。
"""
import asyncio
import sys
from pathlib import Path

PROJECT_ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(PROJECT_ROOT))

from evals.evalkit import checks as C  # noqa: E402
from evals.evalkit.runner import score_group  # noqa: E402
from services.database import engine  # noqa: E402

OUT_DIR = PROJECT_ROOT / "evals" / "out"
GOLD = PROJECT_ROOT / "evals" / "b_group" / "gold_frozen_2026-12-12.json"

# 题号 → 判定方式。标准答案字段路径写在原语参数里。
CHECKS = {
    # 单值：浮点带 0.01 容差 / 整数严格相等
    "B01": C.scalar(("value",), cast=float, tol=0.01, fmt="{:,.2f}"),
    "B02": C.scalar(("value",), cast=int),
    "B03": C.scalar(("value",), cast=int),
    "B10": C.scalar(("value",), cast=int),
    # 一问三值：按结果集顺序逐个比
    "B04": C.multi_scalar(
        [
            {"path": ("value", 0), "cast": float, "tol": 0.01, "fmt": "{:,.2f}"},
            {"path": ("value", 1), "cast": int},
            {"path": ("value", 2), "cast": int},
        ]
    ),
    # 榜单第一：名称 + 数值，防商品重名误判
    "B05": C.name_value(("top1",)),
    "B06": C.name_value(("top1",)),
    "B07": C.name_value(("top1",)),
    # 明细列表：行数 + 库存合计
    "B08": C.rows_sum(col="stock", cast=int, sum_tol=None, sum_fmt=","),
    "B09": C.rows_sum(col="stock", cast=int, sum_tol=None, sum_fmt=","),
    # 逐日序列：行数 + 销售额合计，且不接受「只给一个总数」
    "B12": C.rows_sum(
        "rows",
        "total",
        col=None,
        cast=float,
        sum_tol=0.01,
        sum_fmt=",.2f",
        reject_single_value=True,
    ),
    # 分组分布：整体字典相等
    "B11": C.mapping("by_status", total_key="total"),
}


def resolve_raw(arg: str | None) -> Path:
    if not arg:
        return OUT_DIR / "b_group_raw.json"
    p = Path(arg)
    if p.is_absolute() or p.exists():
        return p
    return OUT_DIR / p


async def main():
    raw = resolve_raw(sys.argv[1] if len(sys.argv) > 1 else None)
    out = Path(sys.argv[2]) if len(sys.argv) > 2 else None
    if not raw.exists():
        raise SystemExit(f"原始记录不存在：{raw}")

    async with engine.connect() as conn:
        summary = await score_group(
            raw_path=raw,
            gold_path=GOLD,
            checks=CHECKS,
            conn=conn,
            out_path=out,
        )
    await engine.dispose()

    if summary["failed_ids"]:
        print(f"失败题号：{', '.join(summary['failed_ids'])}")


if __name__ == "__main__":
    asyncio.run(main())
