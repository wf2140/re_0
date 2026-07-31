# State类型定义
from typing import TypedDict
class AgentState(TypedDict):
    """Agent的全局状态，每个节点返回的字典会自动合并到这里"""
    # 用户原始提问
    question: str

    # 意图分类结果，可选值:"date_query" | "chat"
    # 初始为空字符串，classify会填充
    intent: str

    # LLM 生成的sql语句
    # generate_sql节点填充
    sql: str

    # sql执行结果（从数据库返回的原始数据）
    # execute_sql节点填充
    query_result: str

    # 最终回复
    # generate_answer或者handle_error 节点填充
    final_answer: str

    # 错误信息
    # execute_sql节点失败填充,成功时留空
    # 条件边 rout_by_execution会检查这个字段决定走向
    error: str

    # 是否命中缓存
    # check_cache节点填充,为true时跳过sql生成和执行
    cached: bool