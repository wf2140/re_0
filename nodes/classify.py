import json
import re
from http.client import responses

from loguru import logger
from langchain_core.messages import HumanMessage, AIMessage, SystemMessage
from markdown_it.common.entities import entities

from config import settings
from prompts.classify import CLASSIFY_SYSTEM_PROMPT,CLASSIFY_USER_PROMPT
from state import AgentState,EntitiesDict
from services.llm import get_llm



def _format_history(messages: list, max_messages: int = 10) -> str:
    """格式化历史消息为文本，只保留最近 N 条

    输入：[HumanMessage("上个月销售额"), AIMessage("12.3万元"), ...]
    输出：
        用户：上个月销售额是多少？
        AI：上个月销售额为 12.3 万元。
        用户：那利润率呢？
    """
    if not messages:
        return "没有历史"
    messages = messages[-max_messages:]
    lines = []
    for message in messages:
        if isinstance(message,HumanMessage):
            lines.append(f"用户: {message.content}")
        elif isinstance(message,AIMessage):
            lines.append(f"AI: {message.content}")
    return "\n".join(lines)

def _parse_classify_output(raw_output: str)->dict:
    try:
        return json.loads(raw_output)
    except json.JSONDecodeError:
        pass # 失败不报错继续下去
    match = re.search(r'\{.*\}', raw_output)
    if match:
        try:
            return json.loads(match.group())
        except json.JSONDecodeError:
            pass
    # 尝试3：彻底失败，返回空字典，让外层走兜底
    return {}


async def classify(state: AgentState)->dict:
    question = state.get("question","")
    messages_count = len(state.get("messages",[]))
    logger.info(f"[classify] 入口 | question={question[:50]}... | messages={messages_count}")

    chat_history = _format_history(state.get("messages",[]))
    logger.debug(f"[classify] 历史格式化后：\n{chat_history}")

    messages = [
        SystemMessage(content=CLASSIFY_SYSTEM_PROMPT.format(chat_history=chat_history, question=question)),
        HumanMessage(content=CLASSIFY_USER_PROMPT.format(question=question)),
    ]
    llm = get_llm()
    logger.debug(f"[classify] 即将调用 LLM | model={settings.qwen_model}")

    response = await llm.ainvoke(messages)
    logger.debug(f"[classify] LLM原始输出 | {response.content[:200]}")

    classify_d = _parse_classify_output(response.content)
    logger.debug(f"[classify] 解析结果 | intent={classify_d.get('intent')} | entities={classify_d.get('entities')} | clarified_question={classify_d.get('clarified_question')}")
    if not classify_d or "intent" not in classify_d:
        logger.warning(f"LLM 输出解析失败，走关键词兜底。原始输出：{response.content[:100]}")
        classify_d=_format_classify(question)
        logger.debug(f"[classify] 兜底结果 | intent={classify_d.get('intent')}")
        return classify_d
    # if not classify_d or "intent" not in classify_d:
    #     classify_d = _format_classify(question)  # ← 兜底函数返回的 dict 里如果有 clarified_question，就不用额外处理
    #     return classify_d
    logger.info(f"[classify] 出口 | intent={classify_d.get('intent')} | entities={classify_d.get('entities')},clarified_question={classify_d.get('clarified_question')}")
    return classify_d


def _format_classify(question: str) -> dict:
    """关键词兜底分类，原则：宁可保守，不要激进"""

    metric_keywords = ["销售额", "销量", "订单数", "利润", "成本", "库存", "退货", "增长率", "客单价"]
    time_keywords = ["今天", "昨天", "本周", "上周", "本月", "上个月", "今年", "去年", "最近", "过去"]
    data_keywords = ["销售", "订单", "产品", "用户", "数据", "统计", "查询"]

    # 1. 独立判断每个类别是否命中
    has_metric = any(kw in question for kw in metric_keywords)
    has_time = any(kw in question for kw in time_keywords)
    has_data = any(kw in question for kw in data_keywords)

    # 2. 根据命中组合决定意图
    if not has_data and not has_metric:
        # 跟数据完全无关 → other
        return {"intent": "other", "entities": {"time": None, "metric": None, "dimension": None},"clarified_question": question}

    if has_metric and has_time:
        # 同时有指标+时间 → 高置信度 data_query
        return {"intent": "data_query", "entities": {"time": None, "metric": None, "dimension": None},"clarified_question": question}

    # 3. 其他情况（有数据词但不明确）→ chat
    return {"intent": "chat", "entities": {"time": None, "metric": None, "dimension": None},"clarified_question": question}

# def _format_classify(question: str)->dict:
#     classify_d = dict()
#     # 指标关键词（"销售额"、"订单数"、"利润"等）
#     metric_keywords = ["销售额", "销量", "订单数", "利润", "成本", "库存", "退货", "增长率", "客单价"]
#
#     # 时间关键词（"今天"、"上个月"、"最近"等）
#     time_keywords = ["今天", "昨天", "本周", "上周", "本月", "上个月", "今年", "去年", "最近", "过去"]
#
#     # 数据相关词汇（兜底用，碰到这些但不明确时判 chat）
#     data_keywords = ["销售", "订单", "产品", "用户", "数据", "统计", "查询"]
#     kw_sum = 0
#     if any(kw in question for kw in metric_keywords):
#
#         classify_d[entities] = {"metric": f"{kw}"}
#         kw_sum +=1
#
#     if any(kw in question for kw in time_keywords):
#         classify_d[entities] = {"time": f"{kw}"}
#         kw_sum +=1
#
#     if any(kw in question for kw in data_keywords):
#         classify_d[entities] = {"date": f"{kw}"}
#         kw_sum +=1
#
#     if kw_sum == 0:
#         classify_d["intent"] = "others"
#     elif kw_sum <= 2:
#         classify_d["intent"] = "chat"
#     else:
#         classify_d["intent"] = "data_query"
#     return classify_d


