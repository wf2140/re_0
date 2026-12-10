# State类型定义
from typing import TypedDict
from langchain_core.messages import BaseMessage
from langgraph.graph.message import add_messages
from typing import Annotated

class EntitiesDict(TypedDict):
    time: str | None
    metric: str | None
    dimension: str | None
class AgentState(TypedDict, total=False):
    """Agent的全局状态，每个节点返回的字典会自动合并到这里"""
    # 用户原始提问
    question: str

    # classify 节点结合对话历史改写后的question
    clarified_question: str

    # 意图分类结果，可选值:"data_query" | "chat" | “other”
    # 初始为空字符串，classify会填充
    intent: str

    # llm分类提取时的实体（时间，指标，维度）
    entities: EntitiesDict

    # classify 记录本次用到的默认口径，例如「时间范围：用户未指定，默认最近30天」
    # 由 generate_answer 负责告知用户，避免用户把默认条件当成自己指定的条件
    applied_defaults: list[str]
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
    # check_cache节点填充,为true时只跳过 SQL 生成，仍然执行缓存 SQL
    cached: bool

    # 对话历史（langgraph 用message这个特殊的key做记忆管理）
    # 改成由 add_messages 负责合并，checkpointer 负责保存和恢复状态
    messages: Annotated[list[BaseMessage], add_messages]