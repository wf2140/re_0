# services/cache.py --Redis 缓存封装
# 职责：连接Redis,提供缓存读写方法
# 降级策略：Redis 不可用时返回None，不阻塞主流程

import json
import hashlib
import redis.asyncio as aioredis
from prompts.sql import SQL_SYSTEM_PROMPT
# redis.asyncio 时redis库 4.x+ 的异步模块
# 旧版需要单独装aioredis，现在合并进redis主库了

from loguru import  logger
from config import settings

# 创建Redis异步客户端
# decode_responses=Ture ->自动把bytes解码为str，不用手动 decode
redis_client = aioredis.Redis(
    host=settings.redis_host,
    port=settings.redis_port,
    password=settings.redis_password,
    decode_responses=True,
)

PROMPT_VERSION = hashlib.md5(SQL_SYSTEM_PROMPT.encode("utf-8")).hexdigest()[:8]

def _make_cache_key(question:str)->str:
    """生成缓存key

    输入：上个月销售额是多少？
    输出： “sql_cache:a1b2c3d4e5...”

    用 MD5 的原因：
    1.问题可能会很长（几百字），直接当key可能超过Redis 建议长度
    2.相同问题->相同哈希->保证缓存命中
    3.sql_cache:前缀区分不同类型缓存
    """

    question_hash = hashlib.md5(question.encode("utf-8")).hexdigest()
    return f"sql_cache:{PROMPT_VERSION}:{question_hash}"

async def get_cached_result(question:str)->dict | None:
    """查缓存，命中返回dict，没命中返回None
    输入：question：上个销售额多少？
    输出：{"query_result“:”...“,”final_answer“:"...”} 或者 None
    """
    try:
        key = _make_cache_key(question)
        value = await  redis_client.get(key)
        if value:
            logger.info(f"缓存命中：{question[:30]}...")
            return json.loads(value) # 把json字符串变成python dict
        else:
            logger.info(f"缓存未命中：{question[:30]}...")
            return None
    except Exception as e:
        # Redis 挂了不影响主流程
        logger.warning(f"Redis 连接异常：{e},降级为直接查询")
        return None

async def set_cached_result(
        question:str,
        result:dict,
        ttl:int = 3600 # 默认一小时
)->None:
    """写入缓存
    输入：
        question:"上个月销售额是多少？"
        result: {”query_result“:"...","final_answer":"..."}
        ttl:过期时间（秒） 默认3600s = 1 小时
    """
    try:
        key = _make_cache_key(question)
        await redis_client.setex(
            key,
            ttl,
            json.dumps(result)
        )
        logger.info(f"已缓存：{question[:30]}...(TTL={ttl}秒)")
    except Exception as e:
        logger.warning(f"缓存写入失败：{e}")


