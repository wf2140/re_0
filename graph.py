# graph.py graph图
from langgraph.graph import StateGraph,END
from langgraph.checkpoint.memory import MemorySaver
from state import AgentState
from nodes.check_cache import check_cache
from nodes.classify import classify
from nodes.execute_sql import execute_sql
from nodes.generate_answer import generate_answer
from nodes.generate_sql import generate_sql
from nodes.handle_error import handle_error

def route_by_intent(state:AgentState)->str:
    """classify 之后：根据意图走不同分支"""
    if state["intent"] == "date_query":
        return "check_cache"
    elif state["intent"] == "chat":
        return "generate_answer"
    elif state["intent"] == "other":
        return "generate_answer"
    return "generate_answer"


def route_by_cache(state:AgentState)->str:
    """check_cache之后，命中则跳过sql"""
    if state.get("cached"):
        return "execute_sql"
    return "generate_sql"
def route_by_sql(state:AgentState)->str:
    """generate_sql 之后，sql 为空则走错误处理"""
    if  not state.get("sql","").strip():
        return "handle_error"
    return "execute_sql"
def route_by_execute(state:AgentState)->str:
    """execute_sql 之后 有error 则走handle_error,没有则是generate_answer"""
    if state.get("error"):
        return "handle_error"
    return "generate_answer"

graph = StateGraph(AgentState)

# 注册节点：
graph.add_node("classify",classify)
graph.add_node("execute_sql",execute_sql)
graph.add_node("check_cache",check_cache)
graph.add_node("generate_sql",generate_sql)
graph.add_node("generate_answer",generate_answer)
graph.add_node("handle_error",handle_error)

# 设置入口：
graph.set_entry_point("classify")

# 条件边：
graph.add_conditional_edges(
    "classify",
    route_by_intent,
    {
        "check_cache":"check_cache",
        "generate_answer":"generate_answer"
    }
)
graph.add_conditional_edges(
    "check_cache",
    route_by_cache,
    {
        "execute_sql":"execute_sql",
        "generate_sql":"generate_sql"
    }
)

graph.add_conditional_edges(
    "generate_sql",
    route_by_sql,
    {
        "execute_sql":"execute_sql",
        "handle_error":"handle_error",
    }
)
graph.add_conditional_edges(
    "execute_sql",
    route_by_execute,
    {
        "generate_answer":"generate_answer",
        "handle_error":"handle_error",
    }
)

# 普通边：
graph.add_edge("handle_error",END)
graph.add_edge("generate_answer",END)

# 记忆管理其
memory = MemorySaver()

# 编译
app = graph.compile(checkpointer=memory)