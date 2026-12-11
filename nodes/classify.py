import json

from loguru import logger
from langchain_core.messages import HumanMessage, AIMessage, SystemMessage

from config import settings
from prompts.classify import CLASSIFY_SYSTEM_PROMPT, CLASSIFY_USER_PROMPT
from state import AgentState, EntitiesDict
from services.llm import get_llm

# 合法意图范围
VALID_INTENTS = {"data_query", "chat", "other"}

# entities 必须包含的字段
ENTITY_FIELDS = {"time", "metric", "dimension"}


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
        if isinstance(message, HumanMessage):
            lines.append(f"用户: {message.content}")
        elif isinstance(message, AIMessage):
            lines.append(f"AI: {message.content}")
    return "\n".join(lines)


def _parse_classify_output(raw_output: str) -> dict:
    """解析 LLM 输出的 JSON。

    兼容：
        1. 直接输出 JSON
        2. 使用 Markdown 代码块包裹 JSON
        3. JSON 前后带有少量解释文字
    解析失败返回空字典，由外层触发 fallback。
    """
    if not isinstance(raw_output, str) or not raw_output.strip():
        return {}

    raw_output = raw_output.strip()

    # 第一次：尝试直接解析
    try:
        result = json.loads(raw_output)
        return result if isinstance(result, dict) else {}
    except json.JSONDecodeError:
        pass

    # 第二次：尝试从文本中提取 JSON 对象
    # 使用 raw_decode，避免简单正则贪婪匹配多个大括号
    decoder = json.JSONDecoder()
    for index, char in enumerate(raw_output):
        if char != "{":
            continue
        try:
            result, _ = decoder.raw_decode(raw_output[index:])
            if isinstance(result, dict):
                return result
        except json.JSONDecodeError:
            continue

    return {}


def _validate_classify_output(data: dict) -> tuple[bool, str]:
    """校验 classify 的输出结构。

    返回：
        (True, "")：校验通过
        (False, 原因)：校验失败
    """
    if not isinstance(data, dict):
        return False, "输出不是 JSON 对象"

    # 1. 检查 intent
    intent = data.get("intent")
    if not isinstance(intent, str):
        return False, "intent 缺失或类型不是字符串"
    if intent not in VALID_INTENTS:
        return False, f"intent 不合法：{intent}"

    # 2. 检查 entities
    entities = data.get("entities")
    if not isinstance(entities, dict):
        return False, "entities 缺失或类型不是字典"

    missing_fields = ENTITY_FIELDS - entities.keys()
    if missing_fields:
        return False, f"entities 缺少字段：{missing_fields}"

    for field in ENTITY_FIELDS:
        value = entities[field]
        if value is not None and not isinstance(value, str):
            return False, f"entities.{field} 必须是字符串或 None"

    # 3. 检查 clarified_question
    clarified_question = data.get("clarified_question")
    if not isinstance(clarified_question, str) or not clarified_question.strip():
        return False, "clarified_question 缺失或为空"

    # 4. 检查 applied_defaults
    applied_defaults = data.get("applied_defaults")
    if not isinstance(applied_defaults, list):
        return False, "applied_defaults 缺失或类型不是列表"
    if not all(isinstance(item, str) for item in applied_defaults):
        return False, "applied_defaults 中存在非字符串元素"

    return True, ""


def _format_classify(question: str) -> dict:
    """关键词兜底分类。

    注意：
        这是 LLM 输出异常时使用的基础备用方案，
        不追求替代 LLM 的完整语义理解。
        无论分类结果是什么，都返回完整的 classify 数据结构。
    """
    question = question or ""

    # 统一的返回结构
    def build_result(
        intent: str,
        time: str | None = None,
        metric: str | None = None,
        dimension: str | None = None,
        clarified_question: str | None = None,
        applied_defaults: list[str] | None = None,
    ) -> dict:
        entities: EntitiesDict = {
            "time": time,
            "metric": metric,
            "dimension": dimension,
        }
        return {
            "intent": intent,
            "entities": entities,
            "clarified_question": clarified_question or question,
            "applied_defaults": applied_defaults or [],
        }

    # 1. 元数据查询
    metadata_keywords = [
        "有哪些字段",
        "字段有哪些",
        "表结构",
        "字段名",
        "列名",
        "有哪些列",
        "枚举值",
        "有哪几种",
        "有哪些状态",
    ]
    if any(keyword in question for keyword in metadata_keywords):
        table_names = ["orders", "products", "users"]
        dimension = next(
            (table for table in table_names if table in question),
            None,
        )
        return build_result(
            intent="data_query",
            metric="元数据",
            dimension=dimension,
        )

    # 2. 不支持的指标
    unsupported_metrics = ["利润率", "毛利率", "利润", "毛利", "成本"]
    unsupported_metric = next(
        (metric for metric in unsupported_metrics if metric in question),
        None,
    )
    if unsupported_metric:
        return build_result(
            intent="chat",
            metric=unsupported_metric,
            clarified_question=(
                f"{question}。当前数据库缺少成本数据，无法准确计算"
                f"{unsupported_metric}。"
            ),
        )

    # 3. 综合经营分析
    overview_keywords = [
        "最近业绩怎么样",
        "最近经营情况如何",
        "整体销售表现如何",
        "最近生意怎么样",
        "整体经营情况",
    ]
    product_overview_keywords = [
        "哪个产品表现最好",
        "哪些产品卖得最好",
        "产品排名",
        "产品表现",
    ]
    is_overview = any(keyword in question for keyword in overview_keywords)
    is_product_overview = any(
        keyword in question for keyword in product_overview_keywords
    )

    # 4. 单指标识别
    metric_groups = [
        ("销售额", ["销售额", "销售金额", "营业额"]),
        ("销售数量", ["销售数量", "销量", "卖了多少件"]),
        ("订单数量", ["订单数量", "订单数", "多少订单"]),
        ("库存", ["库存", "库存数量", "剩余库存"]),
        ("退货", ["退货", "退款"]),
        ("增长率", ["增长率", "增长幅度"]),
        ("客单价", ["客单价", "平均订单金额"]),
    ]
    detected_metrics = []
    for metric_name, keywords in metric_groups:
        if any(keyword in question for keyword in keywords):
            detected_metrics.append(metric_name)

    # 综合经营分析覆盖单指标识别
    if is_overview or is_product_overview:
        metric = "销售额、销售数量、订单数量"
    else:
        metric = "、".join(detected_metrics) if detected_metrics else None

    # 5. 维度识别
    if is_product_overview or "产品" in question or "商品" in question:
        dimension = "产品"
    elif "用户" in question or "客户" in question:
        dimension = "用户"
    elif is_overview:
        dimension = "整体经营"
    else:
        dimension = None

    # 6. 判断是不是业务数据查询
    has_data_keyword = any(
        keyword in question
        for keyword in [
            "销售",
            "订单",
            "产品",
            "商品",
            "用户",
            "数据",
            "统计",
            "查询",
            "库存",
            "退货",
            "退款",
        ]
    )
    has_metric = bool(detected_metrics) or is_overview or is_product_overview

    if not has_metric:
        # 有模糊分析意图，但分析目标不明确
        vague_keywords = ["表现", "情况怎么样", "分析一下", "业绩", "经营"]
        if has_data_keyword or any(keyword in question for keyword in vague_keywords):
            return build_result(intent="chat")
        return build_result(intent="other")

    # 7. 不需要订单时间口径的查询
    # 库存属于商品静态信息，不应该默认套用最近30天和订单状态
    if metric == "库存":
        return build_result(
            intent="data_query",
            metric=metric,
            dimension=dimension,
        )

    # 8. 订单类查询的默认时间和订单状态
    applied_defaults = []
    time_keywords = [
        "最近30天",
        "过去30天",
        "上个月",
        "上周",
        "昨天",
        "今天",
        "本周",
        "本月",
        "去年",
        "今年",
        "最近",
        "过去",
    ]
    detected_time = next(
        (keyword for keyword in time_keywords if keyword in question),
        None,
    )

    # 订单类指标需要时间范围；用户没指定时使用默认值
    order_metrics = {"销售额", "销售数量", "订单数量"}
    if (
        any(item in order_metrics for item in detected_metrics)
        or is_overview
        or is_product_overview
    ):
        if detected_time:
            time = detected_time
        else:
            time = "最近30天"
            applied_defaults.append("时间范围：用户未指定，默认最近30天")

        # 用户未指定订单状态时采用项目默认口径
        status_keywords = ["已完成", "已支付", "待支付", "已取消", "已退款"]
        if not any(keyword in question for keyword in status_keywords):
            applied_defaults.append(
                "订单状态：用户未指定，默认仅统计已完成、已支付订单"
            )
    else:
        time = detected_time

    return build_result(
        intent="data_query",
        time=time,
        metric=metric,
        dimension=dimension,
        applied_defaults=applied_defaults,
    )


async def classify(state: AgentState) -> dict:
    """意图分类节点：LLM 分类，结构校验失败时使用 fallback。"""

    question = state.get("question", "")
    messages_count = len(state.get("messages", []))

    logger.info(
        f"[classify] 入口 | question={question[:50]}... "
        f"| messages={messages_count}"
    )

    chat_history = _format_history(state.get("messages", []))
    logger.debug(f"[classify] 历史格式化后：\n{chat_history}")

    messages = [
        SystemMessage(
            content=CLASSIFY_SYSTEM_PROMPT.format(
                chat_history=chat_history,
                question=question,
            )
        ),
        HumanMessage(content=CLASSIFY_USER_PROMPT.format(question=question)),
    ]
    llm = get_llm()
    logger.debug(f"[classify] 即将调用 LLM | model={settings.qwen_model}")

    try:
        response = await llm.ainvoke(messages)
        raw_output = response.content
        if not isinstance(raw_output, str):
            raw_output = str(raw_output)
    except Exception as e:
        logger.exception(f"[classify] LLM 调用失败：{e}，启动 fallback")
        classify_d = _format_classify(question)
        logger.warning(
            f"[classify] LLM 异常 fallback 结果 | "
            f"intent={classify_d['intent']} | "
            f"entities={classify_d['entities']} | "
            f"applied_defaults={classify_d['applied_defaults']}"
        )
        return classify_d

    logger.debug(f"[classify] LLM 原始输出 | {raw_output[:200]}")

    # 第一步：解析 JSON
    classify_d = _parse_classify_output(raw_output)

    # 第二步：验证结构
    is_valid, error_reason = _validate_classify_output(classify_d)
    if not is_valid:
        logger.warning(
            f"[classify] LLM 输出结构校验失败：{error_reason}，启动 fallback"
        )
        classify_d = _format_classify(question)
        logger.info(
            f"[classify] fallback 结果 | "
            f"intent={classify_d['intent']} | "
            f"entities={classify_d['entities']} | "
            f"applied_defaults={classify_d['applied_defaults']}"
        )
        return classify_d

    logger.info(
        f"[classify] 出口 | "
        f"intent={classify_d['intent']} | "
        f"entities={classify_d['entities']} | "
        f"applied_defaults={classify_d['applied_defaults']}"
    )

    # 只返回 State 中约定的字段，避免额外字段流入后续节点
    return {
        "intent": classify_d["intent"],
        "entities": {
            "time": classify_d["entities"]["time"],
            "metric": classify_d["entities"]["metric"],
            "dimension": classify_d["entities"]["dimension"],
        },
        "clarified_question": classify_d["clarified_question"],
        "applied_defaults": classify_d["applied_defaults"],
    }
