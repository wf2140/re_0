# nodes/handle_error.py - 错误处理节点
# 职责：根据错误类型返回用户友好提示，技术细节写入日志

from loguru import logger
from state import AgentState

async def handle_error(state: AgentState) -> dict:
    error = state.get("error", "")
    logger.info(f"[handle_error] 入口 | error={error[:100]}...")
    logger.error(f"[handle_error] 原始技术错误: {error}")  # 完整记录到日志文件

    # 根据错误类型匹配用户友好话术
    if "已拦截" in error:
        user_msg = "抱歉，您的查询包含不允许的操作，已被系统拦截。如有疑问请联系管理员。"
    elif "doesn't exist" in error.lower() or "表中无" in error:
        user_msg = "抱歉，您查询的表或字段不存在，请检查后重试。"
    elif "无法执行写操作" in error or "数据查询权限" in error:
        user_msg = "抱歉，当前系统只支持数据查询，不支持修改或删除操作。"
    elif "LLM 调用失败" in error:
        user_msg = "抱歉，AI 服务暂时不可用，请稍后重试。"
    else:
        user_msg = "抱歉，查询出错了，请稍后重试或检查查询条件。"

    logger.info(f"[handle_error] 出口 | final_answer={user_msg[:50]}...")
    return {"final_answer": user_msg}