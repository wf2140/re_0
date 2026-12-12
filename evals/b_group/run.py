# -*- coding: utf-8 -*-
"""B 组跑题脚本：只采集原始事实，不做任何判定。

用法：
    .venv/Scripts/python.exe -m evals.b_group.run          # 不标轮次
    .venv/Scripts/python.exe -m evals.b_group.run r6       # 标记为 r6

设计原则：
1. 只采集事实，不修改 Agent 行为
2. 每题独立 thread_id，避免多轮上下文污染
3. 跑之前清空这 12 题的 Redis 缓存，保证测的是真实生成而不是缓存回放
4. 独立复算一遍 SQL，用于和标准答案对比
"""
import asyncio
import json
import sys
import time
import traceback
import uuid
from datetime import datetime
from pathlib import Path

PROJECT_ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(PROJECT_ROOT))

from loguru import logger  # noqa: E402

logger.remove()
logger.add(sys.stderr, level="WARNING")

from sqlalchemy import text  # noqa: E402

from evals.b_group.questions import QUESTIONS  # noqa: E402
from graph import app  # noqa: E402
from services.cache import _make_cache_key, redis_client  # noqa: E402
from services.database import engine  # noqa: E402

OUT_DIR = PROJECT_ROOT / "evals" / "out"
TIMEOUT_PER_Q = 180


def _jsonable(v):
    """把 Decimal / date / 其它不可序列化对象转成字符串。"""
    try:
        json.dumps(v)
        return v
    except TypeError:
        return str(v)


async def clear_cache(questions):
    """清空这批问题的缓存 key，返回实际删除数量。"""
    deleted = 0
    for _, q in questions:
        try:
            deleted += int(await redis_client.delete(_make_cache_key(q)) or 0)
        except Exception as e:  # noqa: BLE001
            print(f"[warn] 清缓存失败（{q}）: {e}")
    return deleted


async def replay_sql(sql: str):
    """独立复算：把 Agent 生成的 SQL 再跑一遍，拿原始行。只用于取证。"""
    if not sql or not sql.strip():
        return {"ok": False, "error": "sql 为空", "rows": None, "row_count": None}
    try:
        async with engine.connect() as conn:
            result = await conn.execute(text(sql))
            rows = result.fetchall()
            cols = list(result.keys())
            data = [[_jsonable(x) for x in row] for row in rows]
        return {"ok": True, "error": "", "columns": cols, "rows": data, "row_count": len(data)}
    except Exception as e:  # noqa: BLE001
        return {"ok": False, "error": f"{type(e).__name__}: {e}", "rows": None, "row_count": None}


async def run_one(qid: str, question: str) -> dict:
    tid = f"eval-{qid}-{uuid.uuid4().hex[:8]}"
    cfg = {"configurable": {"thread_id": tid}, "recursion_limit": 30}
    started = time.perf_counter()
    record = {
        "id": qid,
        "question": question,
        "thread_id": tid,
        "started_at": datetime.now().isoformat(timespec="seconds"),
    }
    try:
        state = await asyncio.wait_for(
            app.ainvoke({"question": question}, config=cfg),
            timeout=TIMEOUT_PER_Q,
        )
        record["invoke_ok"] = True
        for k in ("intent", "entities", "clarified_question", "applied_defaults",
                  "cached", "sql", "error", "final_answer"):
            record[k] = state.get(k)
        qr = state.get("query_result") or ""
        record["query_result_len"] = len(qr)
        record["query_result_head"] = qr[:1500]
        record["message_count"] = len(state.get("messages") or [])
    except asyncio.TimeoutError:
        record["invoke_ok"] = False
        record["exception"] = f"TimeoutError: 超过 {TIMEOUT_PER_Q}s"
    except Exception as e:  # noqa: BLE001
        record["invoke_ok"] = False
        record["exception"] = f"{type(e).__name__}: {e}"
        record["traceback"] = traceback.format_exc()[-2000:]

    record["elapsed_s"] = round(time.perf_counter() - started, 3)
    record["replay"] = await replay_sql(record.get("sql") or "")
    return record


async def main():
    OUT_DIR.mkdir(parents=True, exist_ok=True)

    tag = sys.argv[1] if len(sys.argv) > 1 else ""
    print("=" * 70)
    print(f"评估集 V1 · B 组 | {len(QUESTIONS)} 题 | 开始 {datetime.now():%Y-%m-%d %H:%M:%S}"
          + (f" | 轮次标记 {tag}" if tag else ""))
    print("=" * 70)

    try:
        deleted = await clear_cache(QUESTIONS)
        print(f"[准备] 清空缓存 key：{deleted} 个\n")
    except Exception as e:  # noqa: BLE001
        print(f"[准备] 清缓存阶段异常，继续执行：{e}\n")

    results = []
    for qid, q in QUESTIONS:
        print(f"▶ {qid} {q}")
        rec = await run_one(qid, q)
        results.append(rec)
        if rec.get("invoke_ok"):
            rp = rec["replay"]
            rp_desc = f"复算{('成功 ' + str(rp['row_count']) + '行') if rp['ok'] else '失败'}"
            print(
                f"   intent={rec.get('intent')} | cached={rec.get('cached')} | "
                f"{rec['elapsed_s']}s | sql={'有' if rec.get('sql') else '无'} | "
                f"error={rec.get('error') or '-'} | {rp_desc}"
            )
        else:
            print(f"   ✗ 调用异常：{rec.get('exception')}")
        print()

    payload = {
        "meta": {
            "suite": "评估集V1-B组",
            "round": tag or "default",
            "count": len(QUESTIONS),
            "started_at": results[0]["started_at"] if results else None,
            "finished_at": datetime.now().isoformat(timespec="seconds"),
            "note": "原始采集，未做任何判定；标准答案见 b_group/gold_frozen_*.json",
        },
        "results": results,
    }
    out_file = OUT_DIR / (f"b_group_raw_{tag}.json" if tag else "b_group_raw.json")
    out_file.write_text(json.dumps(payload, ensure_ascii=False, indent=2), encoding="utf-8")

    print("=" * 70)
    print(f"完成，原始记录：{out_file}")
    print("=" * 70)

    try:
        await redis_client.aclose()
    except Exception:  # noqa: BLE001
        pass
    await engine.dispose()


if __name__ == "__main__":
    asyncio.run(main())
