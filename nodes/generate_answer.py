# nodes/generate_answer.py 生成回复给用户
import random
from langchain_core.messages import SystemMessage, HumanMessage,AIMessage
from nodes.classify import _format_history
from prompts.answer import  ANSWER_SYSTEM_PROMPT
from state import AgentState,EntitiesDict
from services.llm import get_llm
from loguru import logger
from config import settings

_OTHER_REPLIES = [
    "您好！我是数据分析助手，可以帮您查询订单、产品、用户等业务数据。请问有什么需要分析的？",
    "我专注于数据查询与分析。您可以问我'上个月销售额'、'销量最高的产品'等问题。",
    "有什么业务数据需要我帮您查看吗？比如销售额、订单数、产品排名等。",
]


def _build_scope_note(state: AgentState) -> str:
    """生成「本次统计口径」文本，由代码拼装，不经模型改写。

    原则：
    1. 只展示本次实际生效的条目，不把默认规则清单整份贴出来
    2. 默认值来自 applied_defaults（classify 记录），但必须和 SQL 交叉验证
    3. 固定业务规则（销售额算法等）只在 SQL 确实用了该算法时才声明
    4. 拿不准就不写，宁缺勿错
    """
    sql = (state.get("sql") or "").lower()
    if not sql:
        return ""

    defaults = state.get("applied_defaults") or []
    if not isinstance(defaults, list):
        defaults = [str(defaults)]
    defaults = [d for d in defaults if isinstance(d, str) and d.strip()]

    def _has_default(*keywords: str) -> bool:
        return any(k in d for d in defaults for k in keywords)

    lines = []

    # 时间：classify 记录过时间默认，且 SQL 真的带了时间条件
    if "order_date" in sql and _has_default("时间", "日期"):
        lines.append("- 时间范围：最近 30 天（系统默认，滚动窗口）")

    # 订单状态：classify 记录过状态默认，且 SQL 真的带了状态条件
    if "order_status" in sql and _has_default("状态"):
        lines.append("- 订单状态：已完成、已支付（系统默认）")

    # 销售额：只有 SQL 真的乘了折扣，才敢说"按折扣后计算"
    if "discount_rate" in sql:
        lines.append("- 销售额：按折扣后金额计算，不含运费")
    elif "price" in sql and "quantity" in sql:
        # 涉及销售额却没乘折扣，属于口径违规，不对外声明算法，只留日志
        logger.warning("[generate_answer] SQL 涉及金额计算但未使用折扣公式，已跳出口径声明")

    flat_sql = "".join(sql.split())
    if "count(distinct" in flat_sql and "order_id" in flat_sql:
        lines.append("- 订单数量：按订单号去重统计")

    if not lines:
        return ""
    return "本次统计口径\n" + "\n".join(lines)


async def generate_answer(state: AgentState)->dict:
    intent = state["intent"]
    question = state["question"]
    entities = state.get("entities",{})
    messages_count = len(state.get("messages",[]))
    logger.info(f"[generate_answer] 入口 | question={question[:50]} |intent={intent} | entities={entities} | messages={messages_count}")

    chat_history = _format_history(state.get("messages",[]))
    logger.debug(f"[generate_answer] 历史记忆格式化后：\n{chat_history}")

    if intent == "other":
        result = random.choice(_OTHER_REPLIES)
        logger.info(f"[generate_answer] 出口 | 判断为：other | result={result[:10]}")
        new_messages = [
            HumanMessage(content=question),
            AIMessage(content=result),
        ]
        return {"final_answer": result,"messages":new_messages}

    elif intent == "chat":
        prompt = ANSWER_SYSTEM_PROMPT.format(
            question=question,
            entities=entities,
            chat_history=chat_history,
            query_result="NEED_CLARIFY", # 这是标记
            applied_defaults_text="（无）",
        )
        messages = [
            SystemMessage(content=prompt),
            HumanMessage(content=question),
        ]
        logger.debug(f"[generate_answer] 判定为chat | prompt，转成message")

        llm = get_llm()
        logger.debug(f"[generate_answer] 判定为chat | 即将调用 LLM | model={settings.qwen_model}")

        response = await llm.ainvoke(messages)
        logger.debug(f"[generate_answer] 出口 | LLM原始输出 | {response.content[:200]}")
        new_messages = [
            HumanMessage(content=question),
            AIMessage(content=response.content),
        ]
        return {"final_answer" : response.content,"messages":new_messages}

    elif intent == "data_query":
        scope_note = _build_scope_note(state)
        prompt = ANSWER_SYSTEM_PROMPT.format(
            question=question,
            entities=entities,
            chat_history=chat_history,
            query_result=state["query_result"],
            applied_defaults_text=scope_note or "（无）",
        )
        messages = [
            SystemMessage(content=prompt),
            HumanMessage(content=question),
        ]
        logger.debug(f"[generate_answer] 判定为data_query | 正在解析sql结果:{state["query_result"]}")
        logger.debug(f"[generate_answer] 统计口径块：\n{scope_note or '（无）'}")
        llm = get_llm()
        logger.debug(f"[generate_answer] 判定为data_query | 即将调用 LLM | model={settings.qwen_model}")
        response = await llm.ainvoke(messages)
        logger.debug(f"[generate_answer] 出口 | LLM原始输出 | 结果解读：\n{response.content}")
        # 口径块由代码追加，模型只负责正文；历史里存正文，避免口径污染上下文
        final_answer = response.content
        if scope_note:
            final_answer = f"{response.content}\n\n{scope_note}"
        new_messages = [
            HumanMessage(content=question),
            AIMessage(content=response.content),
        ]
        return {"final_answer" : final_answer,"messages":new_messages}


