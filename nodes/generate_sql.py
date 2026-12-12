# nodes/generate_sql 生成sql，如若没有生成sql，sql返回error
from langchain_core.messages import SystemMessage, HumanMessage
from services.llm import get_llm
from prompts.sql import SQL_SYSTEM_PROMPT, SQL_USER_PROMPT
from state import AgentState,EntitiesDict
from loguru import logger
from services.table_schema import get_table_schemas
from services.sql_sanitizer import strip_code_fence
from nodes.classify import _format_history


async def generate_sql(state: AgentState)->dict:

    question = state.get("clarified_question", state["question"])
    entities = state.get("entities", {})
    logger.info(f"[generate_sql] 入口 | question={question[:50]} | entities={entities}")

    tables_schema = await get_table_schemas()
    logger.debug(f"[generate_sql] 获取表结构 | tables_shema=\n{tables_schema}")

    entities_display = {
        "time":entities.get("time") or "未指定",
        "metric":entities.get("metric") or "未指定",
        "dimension":entities.get("dimension") or "未指定"
    }
    entities_text = f"时间：{entities_display['time']}，指标：{entities_display['metric']}，维度：{entities_display['dimension']}"

    chat_history = _format_history(state.get("messages",[]))
    logger.debug(f"[generate_sql] 历史格式化 | \n{chat_history}")

    prompt = SQL_SYSTEM_PROMPT.format(
        question=question,
        entities=entities_text,
        tables_schema=tables_schema,
        chat_history=chat_history,
    )
    messages = [
        SystemMessage(content=prompt),
        HumanMessage(content=question),
    ]
    try:
        llm = get_llm()
        response = await llm.ainvoke(messages)
        logger.debug(f"[generate_sql] | LLM 返回的内容：\n {response.content}")
    except Exception as e:
        logger.error(f"[generate_sql] | {e}")
        return {"sql": "", "error": f"LLM 调用失败：{str(e)}"}
    # 这个 finally 有严重问题，必须删掉。
    #测试脚本里加 finally → engine.dispose() → 脚本结束，没问题
    # 节点函数里加 finally → engine.dispose() → 连接池被销毁 → 后续所有节点都用不了数据库
    # finally:
    #     await engine.dispose()
    #     logger.info(f"[generate_sql] | 关掉数据池连接")

    if response.content.strip().upper().startswith("ERROR"):
        logger.warning(f"[generate_sql] LLM 返回错误: {response.content}")
        return {"sql": "", "error": response.content}

    # 模型偶尔会无视「不加代码块标记」的要求，返回 ```sql ... ```，必须清洗
    cleaned = strip_code_fence(response.content)
    if cleaned != (response.content or "").strip():
        logger.warning("[generate_sql] 检测到 Markdown 代码围栏，已剥离")
    return {"sql": cleaned}


