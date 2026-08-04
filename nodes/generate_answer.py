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
        prompt = ANSWER_SYSTEM_PROMPT.format(
            question=question,
            entities=entities,
            chat_history=chat_history,
            query_result=state["query_result"],
        )
        messages = [
            SystemMessage(content=prompt),
            HumanMessage(content=question),
            AIMessage(content=prompt),
        ]
        logger.debug(f"[generate_answer] 判定为data_query | 正在解析sql结果:{state["query_result"]}")
        llm = get_llm()
        logger.debug(f"[generate_answer] 判定为data_query | 即将调用 LLM | model={settings.qwen_model}")
        response = await llm.ainvoke(messages)
        logger.debug(f"[generate_answer] 出口 | LLM原始输出 | 结果解读：\n{response.content}")
        new_messages = [
            HumanMessage(content=question),
            AIMessage(content=response.content),
        ]
        return {"final_answer" : response.content,"messages":new_messages}


