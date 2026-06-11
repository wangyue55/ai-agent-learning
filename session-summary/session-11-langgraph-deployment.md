---
date: 2026-05-25
type: reading-note
tags: [Agent, AI-learning, LangGraph, deployment, FastAPI, PostgresSaver, fallback, production, stage-3-summary]
project: ai-agent-learning
status: active
---

# Session 11: LangGraph 部署(第三阶段收尾)

> 阶段: 第三阶段(深耕一个框架)**收尾** | 时长: ~1.5h | 日期: 2026-05-25

---

## 🎯 本节目标(回顾)

把知识管理 agent 从"终端脚本"升级成"可访问的 production 服务",并做 fallback 综合 demo。

- [x] 理解三条部署路线(LangGraph Platform / 自建 FastAPI / 开源替代)
- [x] Part 1: FastAPI 包装(HTTP API + SSE 流式 + PostgresSaver)
- [x] Part 2: reasoning model + fallback 综合 demo
- [x] 第三阶段(Session 7-11)整体收尾

---

## 💡 核心概念(7 条)

### 1. 三条部署路线

| 路线 | 成本 | 控制力 | 适合 |
|---|---|---|---|
| LangGraph Platform | 商业付费 | 低(平台限制) | 不想碰基础设施、快速上线 |
| **自建 FastAPI** | 免费 | 完全 | 学原理、自主可控 |
| 开源替代(Aegra 等) | 免费 | 高 | 要 Platform 功能但不付费 |

LangChain 2026.03 推出 `langgraph deploy` CLI(一行部署),但属于商业 Platform。

### 2. MIT 许可证边界

- **LangGraph 库本身**(langgraph / langchain-core / model integrations)= MIT,真正免费
- **官方 LangGraph Platform**(SaaS 或 Self-Hosted)= 商业产品

自建 FastAPI 路线 = 100% OSS 栈;用官方 Platform = 不再是纯 OSS。

### 3. FastAPI lifespan 管理连接池生命周期

```python
@asynccontextmanager
async def lifespan(app: FastAPI):
    # 启动: 建连接池
    pool = AsyncConnectionPool(conninfo=DB_URI, open=False, kwargs={...})
    await pool.open()
    checkpointer = AsyncPostgresSaver(pool)
    await checkpointer.setup()
    runtime["app"] = graph_builder.compile(checkpointer=checkpointer)
    yield
    # 关闭: 释放连接池
    await pool.close()
```

**Java 类比**: lifespan 的启动/关闭 ≈ Spring 的 `@PostConstruct` / `@PreDestroy`。

### 4. production 必须 PostgresSaver,不能 SqliteSaver

production 通常多 worker 进程(uvicorn/gunicorn 起多个)。SQLite 单文件,多进程并发写锁冲突。PostgreSQL 是真正的并发数据库,多 worker 共享同一 checkpoint 存储。

> "Use MemorySaver for local dev; PostgresSaver for production."

### 5. ⭐ "API 一致 ≠ 配置一致"

Session 8 用 SqliteSaver 几乎零配置。换 PostgresSaver:
- **代码层 API 完全一致** —— `compile(checkpointer=...)` 没变
- **连接层配置是全新的** —— autocommit / prepared statement / 连接池参数

> production 化最容易低估的地方: 业务代码迁移很顺,基础设施配置才是真功夫。SQLite 没有"事务模式""prepared statement""连接池"这些概念,PostgreSQL 全都有。

### 6. `with_fallbacks()` 是 LangChain Runnable 原生能力

```python
model_with_fallback = primary.with_fallbacks([fallback1, fallback2, ...])
```

任何 Runnable(model / chain / bind_tools 后的 model)都能 `.with_fallbacks()`。primary 抛异常 → 自动按顺序试 fallback 链。

**回答 Session 6 的坑**: Session 6 说"Pydantic AI 独家有 FallbackModel,LangGraph 没有"。精确化: LangGraph 本身确实没有,但底层 LangChain Runnable 有 `with_fallbacks()` —— 能力在,只是不叫那个名字、不在 LangGraph 层。

### 7. ⭐ production 容错三件套: Retry + Fallback + CircuitBreaker

`with_fallbacks` 是"每次调用独立触发"——不是"第一次失败后永久切 fallback",而是每轮 LLM 调用都先试 primary。

**这有个 production 含义**: primary 持续挂掉时,每轮都白白浪费一次失败尝试(延迟 + API 开销)。

完整 production 容错需要三层:

| 机制 | 解决 | 本项目 |
|---|---|---|
| **Retry** | 重试同一个 | Session 8 断点续跑 |
| **Fallback** | 换一个 | 本节 with_fallbacks |
| **CircuitBreaker** | primary 连续失败 N 次 → 熔断,一段时间内直接跳过 | 需自加 |

**Java 类比**: 这就是 Resilience4j / Hystrix 的三件套。`with_fallbacks` ≈ Resilience4j 的 `Fallback`,但熔断要自己加或用专门的库。

---

## 🔧 关键代码

### Part 1: FastAPI server (`server.py`)

```python
import os, json
from contextlib import asynccontextmanager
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

DB_URI = os.environ.get("POSTGRES_URI",
    "postgresql://postgres:agent123@localhost:5432/agentdb")

# Graph 定义 (复用 Session 7-10)
model_with_tools = model.bind_tools(tools)

async def call_llm(state: MessagesState, config: RunnableConfig) -> dict:
    response = await model_with_tools.ainvoke(state["messages"], config)
    return {"messages": [response]}

def should_continue(state: MessagesState) -> str:
    return "tools" if state["messages"][-1].tool_calls else END

graph_builder = StateGraph(MessagesState)
graph_builder.add_node("llm", call_llm)
graph_builder.add_node("tools", ToolNode(tools))
graph_builder.add_edge(START, "llm")
graph_builder.add_conditional_edges("llm", should_continue, {"tools": "tools", END: END})
graph_builder.add_edge("tools", "llm")

runtime = {"pool": None, "app": None}

@asynccontextmanager
async def lifespan(app: FastAPI):
    pool = AsyncConnectionPool(
        conninfo=DB_URI, max_size=20, open=False,
        kwargs={                          # ⭐ 关键: PostgresSaver 必需
            "autocommit": True,           # CREATE INDEX CONCURRENTLY 必需
            "prepare_threshold": 0,       # 连接池场景禁用 prepared statement 缓存
        },
    )
    await pool.open()
    checkpointer = AsyncPostgresSaver(pool)
    await checkpointer.setup()            # 建 checkpoint 表 (幂等)
    runtime["pool"] = pool
    runtime["app"] = graph_builder.compile(checkpointer=checkpointer)
    yield
    await pool.close()

app = FastAPI(title="知识管理 Agent", lifespan=lifespan)

class ChatRequest(BaseModel):
    message: str
    thread_id: str

@app.get("/health")
async def health():
    return {"status": "ok", "pool_ready": runtime["pool"] is not None}

@app.post("/chat")
async def chat(req: ChatRequest):
    config = {"configurable": {"thread_id": req.thread_id}}
    result = await runtime["app"].ainvoke(
        {"messages": [{"role": "user", "content": req.message}]}, config=config)
    return {"reply": result["messages"][-1].content, "thread_id": req.thread_id}

@app.post("/chat/stream")
async def chat_stream(req: ChatRequest):
    config = {"configurable": {"thread_id": req.thread_id}}
    async def event_generator():
        async for mode, chunk in runtime["app"].astream(
            {"messages": [{"role": "user", "content": req.message}]},
            config=config, stream_mode=["updates", "messages"]):
            if mode == "messages":
                msg_chunk, _meta = chunk
                if isinstance(msg_chunk, AIMessageChunk) and msg_chunk.content:
                    # 提示: 加 ensure_ascii=False 让中文在 curl 里直接可读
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
```

### Part 2: fallback demo (`agent_fallback.py`)

```python
def build_app(mode: str):
    if mode == "broken":
        primary = ChatDeepSeek(model="deepseek-nonexistent-model").bind_tools(tools)
    else:
        primary = ChatDeepSeek(model="deepseek-reasoner").bind_tools(tools)
    fallback = ChatDeepSeek(model="deepseek-chat").bind_tools(tools)

    # ⭐ LangChain 原生 with_fallbacks —— primary 失败自动切 fallback
    model_with_fallback = primary.with_fallbacks([fallback])

    async def call_llm(state, config):
        response = await model_with_fallback.ainvoke(state["messages"], config)
        return {"messages": [response]}
    # ... build graph
```

`FallbackMonitor` callback override `on_llm_start` / `on_llm_error` / `on_llm_end` 统计失败/成功次数。

---

## 🌟 实测结果

| 模式 | primary | primary 调用 | fallback 触发 | 最终回答 | monitor |
|---|---|---|---|---|---|
| healthy | deepseek-reasoner | 成功 | 否 | 正常 | 失败 0 / 成功 2 |
| broken | 不存在的 model 名 | 失败 | **是** | **正常** | 失败 2 / 成功 2 |

**关键观察**: broken 模式"失败 2 次成功 2 次"——任务有 2 轮 LLM 调用,**每轮** primary 都失败 → fallback 接管。说明 `with_fallbacks` 是**每次调用独立触发**,不是"第一次失败后永久切换"。用户拿到的最终回答完全正常 —— fallback 的价值就是用户无感。

---

## 🚧 踩坑记录

### 坑 1: ⭐ CREATE INDEX CONCURRENTLY cannot run inside a transaction block

- **现象**: `checkpointer.setup()` 报 `psycopg.errors.ActiveSqlTransaction`
- **根因**: `AsyncPostgresSaver.setup()` 内部用 `CREATE INDEX CONCURRENTLY`(建索引不锁表,production 友好)。但 `CONCURRENTLY` 不能在事务块里跑。psycopg 3 连接默认非 autocommit(每次 execute 自动开事务)
- **修复**: 连接池 kwargs 设 `autocommit=True`
  ```python
  AsyncConnectionPool(conninfo=DB_URI, kwargs={
      "autocommit": True,        # CREATE INDEX CONCURRENTLY 必需
      "prepare_threshold": 0,    # 连接池场景禁用 prepared statement 缓存
  })
  ```
- **教训**: `{"autocommit": True, "prepare_threshold": 0}` 是 LangGraph + PostgresSaver 标准配置。PostgreSQL 里某些 DDL(CREATE INDEX CONCURRENTLY / CREATE DATABASE / VACUUM)必须 autocommit 模式 —— 跟 JDBC 的 autocommit 一回事(JDBC 默认 true,psycopg 默认 false)

### 坑 2(小): SSE 中文 unicode 转义

- **现象**: SSE 输出里中文是 `\u4f60` 转义
- **根因**: `json.dumps` 默认 `ensure_ascii=True`
- **影响**: 无 —— 前端 `JSON.parse` 自动还原
- **可选优化**: `json.dumps(data, ensure_ascii=False)` 让 curl 调试时可读

---

## 🎉 第三阶段全景回顾(Session 7-11)

完成了一件完整的事: **把 Session 3 的"能在终端跑的 LangGraph demo",升级成"production-ready 的 agent 服务"**。

| Session | 能力 | production 解决的问题 |
|---|---|---|
| 7 | 流式响应 | 用户体验——别让用户干等 |
| 8 | 持久化 + 断点续跑 | 意外失败的恢复 |
| 9 | HITL | 安全阀——危险动作前等人 |
| 10 | 可观测性 | 看清 agent 在干什么 |
| 11 | 部署 | 变成可访问的服务 + 容错 |

**最终成果**: 一个知识管理 agent,有流式、有跨重启记忆、有人审批、有完整监控、有 HTTP API、有 fallback 容错。

### 第三阶段最大的认知

回看这 5 节踩的坑——streaming 的 callback propagation、Python 3.9→3.12 升级、PostgresSaver 的 autocommit、Langfuse 的代理——**几乎全部在"环境/配置/基础设施"层,不在业务逻辑层**。

> **把 agent 从"能跑"变成"production-ready",80% 的工作量在基础设施,不在 agent 逻辑本身。**

大多数教程停在"agent 能跑"就结束了。第三阶段完整走完了后面那 80%。

---

## 📋 下一步预告: 第四阶段(源码分析)

前三阶段你**自己造** agent。第四阶段**拆解别人的 production 级 agent 源码**:

- **Session 12**: Claude Code 架构分析——agent loop / 工具系统 / 权限设计
- **Session 13**: OpenCode 源码分析——开源 coding agent 的实现
- **Session 14**: OpenClaw + Hermes Agent 对比——多种 agent 架构横向比较

从"会造"到"读懂顶级实现"——从 competent 到 expert 的关键一跃。

---

## 相关文件

- [[CLAUDE]] — 学习项目总指令
- [[session-10-langgraph-observability]] — 上一节(可观测性)
- [[session-12-claude-code-analysis]] — 下一节(占位)
- 代码产出:
  - `code/langgraph-poc/server.py`(Part 1: FastAPI 服务)
  - `code/langgraph-poc/agent_fallback.py`(Part 2: fallback 综合 demo)
