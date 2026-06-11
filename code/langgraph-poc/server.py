"""Part 1: FastAPI 部署 - 把知识管理 agent 暴露成 HTTP 服务"""

import os
import json
from contextlib import asynccontextmanager
from dotenv import load_dotenv
from fastapi import FastAPI
from fastapi.responses import StreamingResponse
from pydantic import BaseModel
from psycopg_pool import AsyncConnectionPool
from langgraph.checkpoint.postgres.aio import AsyncPostgresSaver
from langchain_core.messages import AIMessageChunk
from langchain_core.runnables import RunnableConfig
from langgraph.graph import StateGraph, START, END, MessagesState
from langgraph.prebuilt import ToolNode
from common import model, tools

load_dotenv()

# 生产配置从环境变量读 (这里给默认值方便本地跑)
DB_URI = os.environ.get(
    "POSTGRES_URI",
    "postgresql://postgres:agent123@localhost:5432/agentdb",
)

# ===== Graph 定义 (复用 Session 7-10 的结构) =====
model_with_tools = model.bind_tools(tools)


async def call_llm(state: MessagesState, config: RunnableConfig) -> dict:
    response = await model_with_tools.ainvoke(state["messages"], config)
    return {"messages": [response]}


def should_continue(state: MessagesState) -> str:
    if state["messages"][-1].tool_calls:
        return "tools"
    return END


graph_builder = StateGraph(MessagesState)
graph_builder.add_node("llm", call_llm)
graph_builder.add_node("tools", ToolNode(tools))
graph_builder.add_edge(START, "llm")
graph_builder.add_conditional_edges("llm", should_continue, {"tools": "tools", END: END})
graph_builder.add_edge("tools", "llm")

# 全局状态: 连接池 + 编译后的 graph
runtime = {"pool": None, "app": None}


# ===== FastAPI lifespan: 管理 Postgres 连接池生命周期 =====
@asynccontextmanager
async def lifespan(app: FastAPI):
    # --- 启动 ---
    pool = AsyncConnectionPool(
        conninfo=DB_URI,
        max_size=20,
        open=False,
        kwargs={                          # ⭐ 新增这块
            "autocommit": True,           # CREATE INDEX CONCURRENTLY 必需
            "prepare_threshold": 0,       # 连接池场景禁用 prepared statement 缓存
        },
    )
    await pool.open()
    checkpointer = AsyncPostgresSaver(pool)
    await checkpointer.setup()
    runtime["pool"] = pool
    runtime["app"] = graph_builder.compile(checkpointer=checkpointer)
    print("✅ Agent 服务启动, PostgresSaver 就绪")
    yield
    # --- 关闭 ---
    await pool.close()
    print("🛑 服务关闭, 连接池已释放")


app = FastAPI(title="知识管理 Agent", lifespan=lifespan)


# ===== 请求模型 =====
class ChatRequest(BaseModel):
    message: str
    thread_id: str


# ===== Endpoints =====
@app.get("/health")
async def health():
    return {"status": "ok", "pool_ready": runtime["pool"] is not None}


@app.post("/chat")
async def chat(req: ChatRequest):
    """多轮对话 - 同 thread_id 共享记忆 (PostgresSaver 持久化)"""
    config = {"configurable": {"thread_id": req.thread_id}}
    result = await runtime["app"].ainvoke(
        {"messages": [{"role": "user", "content": req.message}]},
        config=config,
    )
    return {
        "reply": result["messages"][-1].content,
        "thread_id": req.thread_id,
    }


@app.post("/chat/stream")
async def chat_stream(req: ChatRequest):
    """流式对话 - SSE (Server-Sent Events), 复用 Session 7 的流式"""
    config = {"configurable": {"thread_id": req.thread_id}}

    async def event_generator():
        async for mode, chunk in runtime["app"].astream(
            {"messages": [{"role": "user", "content": req.message}]},
            config=config,
            stream_mode=["updates", "messages"],
        ):
            if mode == "messages":
                msg_chunk, _meta = chunk
                if isinstance(msg_chunk, AIMessageChunk) and msg_chunk.content:
                    data = json.dumps({"type": "token", "content": msg_chunk.content})
                    yield f"data: {data}\n\n"
            elif mode == "updates":
                for node_name, node_output in chunk.items():
                    if node_name == "tools":
                        for m in node_output["messages"]:
                            if hasattr(m, "name"):
                                data = json.dumps({"type": "tool", "name": m.name})
                                yield f"data: {data}\n\n"
        yield f"data: {json.dumps({'type': 'done'})}\n\n"

    return StreamingResponse(event_generator(), media_type="text/event-stream")


if __name__ == "__main__":
    import uvicorn
    uvicorn.run("server:app", host="0.0.0.0", port=8000, reload=False)