---
date: 2026-05-11
type: reading-note
tags: [Agent, AI-learning, LangGraph, streaming, callback-propagation, production, RunnableConfig]
project: ai-agent-learning
status: active
---

# Session 7: LangGraph 流式响应

> 阶段: 第三阶段(深耕一个框架) | 时长: ~2h(严重超时,集中在 debug 流式) | 日期: 2026-05-11

---

## 🎯 本节目标(回顾)

第三阶段开始——把 Session 3 的 LangGraph Agent **升级为 production-ready**。本节聚焦流式响应。

- [x] 理解 LangGraph 三层流式架构(updates / messages / astream_events)
- [x] 跑通路径 A(节点进度流式)
- [x] 跑通路径 B(token 级 + 节点进度组合)—— **经历 7 次迭代 debug**
- [x] 打通 LangGraph 1.x 的 callback propagation 完整链路
- [x] 形成三大核心认知,可直接用于 production

---

## 💡 核心概念(7 条)

### 1. 为什么要流式

`invoke()` 让用户等 5-10 秒看到第一个字 → 用户在 5s 时刷新页面、8s 时关闭页面。
**流式让用户立刻看到"正在做什么"**(节点进度、逐字 token、工具状态),同样 8 秒延迟,体验天差地别。

### 2. LangGraph 三层流式架构

```python
# 层 1: 节点进度
async for chunk in app.astream(input, stream_mode="updates"):
    # chunk 形如 {"node_name": {state_update}}
    # 用途: UI 显示"🔍 搜索中..."

# 层 2: Token 级流式 (本节灵魂)
async for chunk in app.astream(input, stream_mode="messages"):
    msg_chunk, metadata = chunk
    if msg_chunk.content:
        print(msg_chunk.content, end="", flush=True)
    # 用途: ChatGPT 那种打字机体验

# 层 3: 全事件流 (最精细)
async for event in app.astream_events(input, version="v2"):
    event_type = event["event"]  # on_chat_model_stream / on_tool_start / ...
    # 用途: production 细粒度可观测
```

### 3. 多 mode 组合是 production 真实写法

```python
async for mode, chunk in app.astream(input, stream_mode=["updates", "messages"]):
    if mode == "messages":
        # token 流式
    elif mode == "updates":
        # 节点进度
```

前端可分发到不同 UI 组件(进度条 + 主文本区)。

### 4. ⭐ 核心认知 1: 同步 invoke() 在 node 里会 buffer streaming

```python
# ❌ 错: 这样 streaming 不工作
def call_llm(state):
    response = model.invoke(state["messages"])
    return {"messages": [response]}

# ✅ 对: 必须 async + ainvoke
async def call_llm(state):
    response = await model.ainvoke(state["messages"])
    return {"messages": [response]}
```

**机制**: 同步 invoke 会阻塞当前线程等 model 全部完成才返回,期间 token callbacks 被 buffer 在节点内,没传到 graph 的事件流。

### 5. ⭐ 核心认知 2: node 必须显式接收 RunnableConfig 并传给 model

```python
# ❌ 错: 看似工作但 token 事件丢失
async def call_llm(state):
    response = await model.ainvoke(state["messages"])
    return {"messages": [response]}

# ✅ 对: 显式接 config 并传递
from langchain_core.runnables import RunnableConfig

async def call_llm(state, config: RunnableConfig):
    response = await model.ainvoke(state["messages"], config)
    return {"messages": [response]}
```

**机制**: LangGraph 通过 RunnableConfig 注入 callback handler 链。Node 必须把 config 传给 model.ainvoke(),才能让 model 内部生成的 token 通过 callbacks 上报。

**为什么 Python 3.11+ 上看似不需要?**: Python 3.11+ 有 PEP 567 contextvars auto-propagation,LangGraph 内部用 contextvars 自动传 config。Python 3.9/3.10 不支持,必须显式传。

**Java 类比**: 像 Spring 的 @Async + ThreadLocal RequestContext——主线程 context 不会自动传到 async 线程,要么用 TaskDecorator,要么显式传。

**生产级 best practice**: **永远显式接 config 并传给 model**。即使今天 Python 3.12 上不需要,framework 内部机制会变,显式传 config 才保证未来不踩坑。

### 6. ⭐ 核心认知 3: stream_mode="messages" 比 astream_events 更稳

`astream_events(version="v2")` 在 Python 3.9 + LangGraph 1.x 上有严重兼容问题(chat-model 事件不 propagate)。

**production 推荐**: 用 `stream_mode=["updates", "messages"]` 多模式组合。

### 7. `isinstance(msg_chunk, AIMessageChunk)` 精确过滤

```python
from langchain_core.messages import AIMessageChunk

if isinstance(msg_chunk, AIMessageChunk) and msg_chunk.content:
    print(msg_chunk.content, end="", flush=True)
```

`stream_mode="messages"` emit 的不只是 AI 输出,还包括 ToolMessage(工具结果)。**ToolMessage 也有 .content 属性**,只能靠 isinstance 精确区分。否则工具结果会跟 model 输出混在一起显示。

---

## 🔧 关键代码(production 级)

### 路径 A: agent_streaming_basic.py(节点进度流式)

```python
import sys, asyncio
from common import model, tools
from langgraph.graph import StateGraph, START, END, MessagesState
from langgraph.prebuilt import ToolNode

model_with_tools = model.bind_tools(tools)

async def call_llm(state):
    response = await model_with_tools.ainvoke(state["messages"])
    return {"messages": [response]}

def should_continue(state):
    if state["messages"][-1].tool_calls:
        return "tools"
    return END

graph = StateGraph(MessagesState)
graph.add_node("llm", call_llm)
graph.add_node("tools", ToolNode(tools))
graph.add_edge(START, "llm")
graph.add_conditional_edges("llm", should_continue, {"tools": "tools", END: END})
graph.add_edge("tools", "llm")
app = graph.compile()


async def main():
    question = sys.argv[1] if len(sys.argv) > 1 else "我有哪些笔记?"
    async for chunk in app.astream(
        {"messages": [{"role": "user", "content": question}]},
        stream_mode="updates",
    ):
        for node_name, node_output in chunk.items():
            print(f"━━━ 节点 '{node_name}' 完成 ━━━")
            last_msg = node_output["messages"][-1]
            if hasattr(last_msg, "tool_calls") and last_msg.tool_calls:
                for tc in last_msg.tool_calls:
                    print(f"  🔧 申请: {tc['name']}({tc['args']})")
            elif last_msg.__class__.__name__ == "ToolMessage":
                print(f"  📊 工具返回: {str(last_msg.content)[:100]}")
            else:
                print(f"  💬 最终回答: {last_msg.content}")

asyncio.run(main())
```

### 路径 B: agent_streaming_advanced.py(production 完整版)

```python
import sys, asyncio
from common import model, tools
from langchain_core.messages import AIMessageChunk
from langchain_core.runnables import RunnableConfig
from langgraph.graph import StateGraph, START, END, MessagesState
from langgraph.prebuilt import ToolNode

model_with_tools = model.bind_tools(tools)


async def call_llm(state: MessagesState, config: RunnableConfig) -> dict:
    """⭐ 必须 async def + 接 config + 传 config。三个缺一不可。"""
    response = await model_with_tools.ainvoke(state["messages"], config)
    return {"messages": [response]}


def should_continue(state: MessagesState) -> str:
    if state["messages"][-1].tool_calls:
        return "tools"
    return END


graph = StateGraph(MessagesState)
graph.add_node("llm", call_llm)
graph.add_node("tools", ToolNode(tools))
graph.add_edge(START, "llm")
graph.add_conditional_edges("llm", should_continue, {"tools": "tools", END: END})
graph.add_edge("tools", "llm")
app = graph.compile()


async def main():
    question = sys.argv[1] if len(sys.argv) > 1 else "AI Agent 设计原则那篇笔记有多少字?"
    print(f"\n>>> 用户问: {question}\n")
    print("━" * 60)

    is_streaming = False

    async for mode, chunk in app.astream(
        {"messages": [{"role": "user", "content": question}]},
        stream_mode=["updates", "messages"],
    ):
        # Token 级流式
        if mode == "messages":
            msg_chunk, _metadata = chunk
            if isinstance(msg_chunk, AIMessageChunk) and msg_chunk.content:
                if not is_streaming:
                    print(f"\n💬 [model 流式]: ", end="", flush=True)
                    is_streaming = True
                print(msg_chunk.content, end="", flush=True)

        # 节点完成事件
        elif mode == "updates":
            for node_name, node_output in chunk.items():
                if is_streaming:
                    print()
                    is_streaming = False

                if node_name == "llm":
                    last_msg = node_output["messages"][-1]
                    if hasattr(last_msg, "tool_calls") and last_msg.tool_calls:
                        for tc in last_msg.tool_calls:
                            print(f"\n🔧 [工具申请] {tc['name']}({tc['args']})")
                elif node_name == "tools":
                    for msg in node_output["messages"]:
                        if hasattr(msg, "name") and hasattr(msg, "content"):
                            content_preview = str(msg.content)[:100]
                            print(f"✅ [工具完成] {msg.name} → {content_preview}")

    print("\n" + "━" * 60)

asyncio.run(main())
```

### common.py 改动(用 ChatDeepSeek 替代 ChatOpenAI)

```python
# 之前:
# from langchain_openai import ChatOpenAI
# model = ChatOpenAI(model="deepseek-chat", api_key=..., base_url=...)

# 改为:
from langchain_deepseek import ChatDeepSeek
model = ChatDeepSeek(model="deepseek-chat")
# api_key 自动从 DEEPSEEK_API_KEY 环境变量读
```

---

## 🚧 7 次迭代踩坑时间线(真实工程纪实)

这是本节最有教育价值的部分。**production 工程的常态**就是这样:一个 feature 看似 30 分钟,真实要 2 小时。

### 迭代 1: 路径 A 跑通 ✅ (10 分钟)
节点进度流式正常工作,显示 `━━━ 节点 'llm' 完成 ━━━` 等。

### 迭代 2: 路径 B token 流没出来 ❌
**现象**: 只看到工具消息,没有 token 一个个蹦出
**初步诊断**: 同步 invoke() 在 node 里 buffer 了 streaming

### 迭代 3: 改 async + ainvoke ❌
**现象**: 还是没 token 流
**新诊断**: ChatOpenAI + base_url(DeepSeek)→ LangChain 官方不推荐,streaming 等高级功能不保证工作

### 迭代 4: 换 ChatDeepSeek ❌
**现象**: 还是没 token 流
**新诊断**: 加 streaming=True 也无效

### 迭代 5: 加 [DEBUG] 打印所有事件类型 ✅(关键诊断)
**发现**: 完全没有 on_chat_model_* 系列事件,只有 on_chain_* 和 on_tool_*。
**确认**: chat model 的 callback 没接入 LangGraph 事件流。
**附带发现**: DEBUG 时缩进搞错,if/elif 块退出了 async for 循环

### 迭代 6: 独立测试 ChatDeepSeek streaming ✅(30 秒诊断)
**测试**: 不经过 LangGraph,直接 `async for chunk in model.astream(...)`
**结果**: ChatDeepSeek 单独 streaming **正常工作**
**结论**: 问题在 LangGraph 集成

### 迭代 7: Claude Code 修复 ✅(终极解决)
**两个改动**:
1. `call_llm(state, config: RunnableConfig)` —— 接 config
2. `ainvoke(state["messages"], config)` —— 传 config 给 model
3. `isinstance(msg_chunk, AIMessageChunk)` —— 修过滤 bug

**根因**: LangGraph 通过 RunnableConfig 注入 callback handler。Node 必须接收并传递 config,callback 链才能连通。Python 3.9 无 contextvars auto-propagation,必须显式传。

---

## 🚧 踩坑记录(从 7 次迭代浓缩)

### 坑 1: 同步 invoke() 在 node 里 buffer streaming

- **现象**: `node` 函数用 `def + invoke()` 时,token streaming 完全失效
- **根因**: 同步阻塞调用让 callback 在 node 内被 buffer,没传到 graph stream
- **修复**: 改 `async def + await ainvoke()`
- **教训**: LangGraph 的 streaming 强依赖 async,从一开始就要 async

### 坑 2: ChatOpenAI + base_url 接 DeepSeek streaming 受限

- **现象**: 配 base_url 后即使 ainvoke 也没 token 流
- **根因**: LangChain 文档明说 "ChatOpenAI targets official OpenAI API specifications only",base_url 设置后会保守降级 streaming 等高级特性
- **修复**: 用 `langchain-deepseek` 包的 ChatDeepSeek 替代
- **教训**: **"OpenAI 兼容 API"在 streaming/reasoning 等高级特性上经常 silently 失效**,production 必须用 provider 专用包

### 坑 3: ⭐ RunnableConfig 必须显式传(最隐蔽)

- **现象**: 即使用了 ChatDeepSeek + async ainvoke,Python 3.9 上 token 事件还是丢
- **根因**: LangGraph 通过 RunnableConfig 链路 propagate callback,node 不接 config 就断链。Python 3.9 无 contextvars auto-propagation
- **修复**:
  ```python
  async def call_llm(state, config: RunnableConfig):
      response = await model.ainvoke(state["messages"], config)
  ```
- **教训**: production 代码**永远显式接 config 并传给 model**,不依赖 framework 内部 auto-propagation

### 坑 4: stream_mode="messages" 会 emit ToolMessage

- **现象**: token 流式开通后,工具结果("69"、"核心框架由...")会作为"model 输出"显示,跟 updates 模式的工具消息重复
- **根因**: `stream_mode="messages"` 不只 emit AIMessage,也 emit ToolMessage
- **修复**: `isinstance(msg_chunk, AIMessageChunk)` 精确过滤
- **教训**: Production 代码用 `isinstance` 精确类型,不靠 `hasattr` 鸭子类型

### 坑 5: astream_events V2 在 Python 3.9 + LangGraph 1.x 不可用

- **现象**: 用 astream_events(version="v2") 完全收不到 on_chat_model_* 事件
- **根因**: LangGraph 1.x 的 astream_events 依赖 contextvars,Python 3.9 不支持
- **修复**: 用 `stream_mode=["updates", "messages"]` 多模式替代
- **教训**: production streaming 用 stream_mode 比 astream_events 更稳

### 坑 6: DEBUG 时缩进错误导致 if 块退出 async for

- **现象**: 加 DEBUG 后工具消息消失
- **根因**: Python 缩进敏感,加 DEBUG 时所有 if/elif 从 8 空格退到 4 空格,退出循环了
- **教训**: Python 不像 Java/JS 有大括号,debug 时改缩进必须**双倍小心**

---

## 🆚 路径 A vs 路径 B 对比

| 维度 | 路径 A (updates) | 路径 B (messages + updates) |
|---|---|---|
| 用户体验 | 见到节点完成才显示 | 逐字蹦出 + 节点完成穿插 |
| 代码复杂度 | 简单 | 中(需 isinstance 过滤 + 状态管理) |
| 适合场景 | 后端 API,前端只要进度 | **真实 ChatGPT 体验,production** |
| 必要 imports | 无特殊 | AIMessageChunk + RunnableConfig |

---

## 📋 Session 8 前置任务: 升级 Python 到 3.12

**强烈建议**:Session 8 开始前升级 Python,避免后续 4 个 session 持续踩 3.9 兼容性坑。

```bash
cd <notebook>/Projects/ai-agent-learning/code/langgraph-poc
uv python install 3.12
uv venv --python 3.12 --force
uv sync
```

理由:
- Session 7 踩的 streaming 坑 90% 跟 Python 3.9 有关
- Session 8(持久化)、9(HITL)、10(可观测)都会重度用 async + callbacks,3.9 会继续踩坑
- 一次升级,后续 session 全部受益

**只升 langgraph-poc 这一个目录**,其他目录保持不动。

---

## 📋 下一步预告

**Session 8: LangGraph 持久化与断点续跑(Checkpointer)**

- 给 graph 加 SqliteSaver / PostgresSaver checkpointer
- 实现真正的 conversation persistence(重启后继续对话)
- 断点续跑:某节点挂了,重启后从该节点继续,messages 不丢
- Time-travel debug:回放 graph 到任意中间状态,改 state 重跑
- **这是 Session 3 LangGraph 一直没用的"State 杀手锏"的真正威力**

---

## 相关文件

- [[CLAUDE]] — 学习项目总指令
- [[session-6-pydantic-ai-comparison]] — 上一节(第二阶段收尾)
- [[session-8-langgraph-persistence]] — 下一节(占位)
- 代码产出:
  - `code/langgraph-poc/agent_streaming_basic.py`(路径 A)
  - `code/langgraph-poc/agent_streaming_advanced.py`(路径 B,production 级)
  - `code/langgraph-poc/test_streaming.py`(诊断 ChatDeepSeek 独立 streaming)
  - `code/langgraph-poc/common.py`(改用 ChatDeepSeek)
