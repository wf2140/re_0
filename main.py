# main.py -FastAPI入口
# 职责：提供/chat端点，接受用户问题，调用编译好的langgraph图，返回结果

import uvicorn
from fastapi import FastAPI
from pydantic import BaseModel
from loguru import logger

import logging_config
from graph import app

# 请求体模型
class ChatRequest(BaseModel):
    """用户发送的聊天请求"""
    question:str
    thread_id:str = "default"

# 响应体模型
class ChatResponse(BaseModel):
    """返回给给用户的聊天响应"""
    answer: str
    intent: str = ""

# FastAPI 应用

fastapi_app = FastAPI(title="数据分析助手 API", version="1.0.0")

# /chat 端点
@fastapi_app.post("/chat",response_model=ChatResponse)
async def chat(request: ChatRequest):
    """接收用户问题，执行langgraph图，返回回复

    数据流：
    ChatRequest->app.ainvoke->state更新-》ChatResponse
    """
    logger.info(f"[API] 收到请求 | thread_id={request.thread_id} | question={request.question}")

    try:
        # 调用连接好的图
        # config 里传thread_id,LangGraph 自动管理该会话的state

        result = await app.ainvoke(
            {"question": request.question},
            config={"configurable":{"thread_id": request.thread_id}},
        )

        final_answer = result.get("final_answer","抱歉，系统未能生成回复。我去鞭策程序员")
        intent = result.get("intent","")
        logger.info(f"[API] 返回结果 | intent={intent} | final_answer={final_answer[:50]}")

        return ChatResponse(answer=final_answer,intent=intent)
    except Exception as e:
        logger.exception(f"[API] 处理请求失败：{e}")
        return ChatResponse(answer="抱歉，系统处理您的请求时出错了，请稍后重试。")

if __name__ == "__main__":
    uvicorn.run("main:fastapi_app", host="0.0.0.0", port=8000,reload=True)
