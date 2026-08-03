# nodes/check_cache.py 负责查缓存，更新state里的cache和query_result
from state import AgentState
from loguru import logger
from services.cache import get_cached_result

async def check_cache(state: AgentState)->dict:
    question = state["question"]
    logger.info(f"[check_cache] 入口 | question:{question[:50]}]")

    result = await get_cached_result(question)
    logger.debug(f"[check_cache] 查缓存 | 返回：\n{result}")
    if result:
        logger.info(f"[check_cache] 出口 | 缓存命中")
        return {"cached": True,"query_result": result["query_result"],"final_answer": result["final_answer"]}
    else:
        logger.info(f"[check_cache] 出口 | 缓存未命中")
        return {"cached":False}
