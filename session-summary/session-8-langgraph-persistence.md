---
date: 2026-05-19
type: reading-note
tags: [Agent, AI-learning, LangGraph, checkpointer, persistence, fault-tolerance, time-travel, SqliteSaver]
project: ai-agent-learning
status: active
---

# Session 8: LangGraph 持久化与断点续跑(Checkpointer)

> 阶段: 第三阶段(深耕一个框架) | 时长: ~1.5h | 日期: 2026-05-19

---

## 🎯 本节目标(回顾)

打开 LangGraph 跟其他所有框架最大的差异化能力——**State 层的持久化与时间旅行**。

- [x] 理清 Context / Memory / Session / Checkpoint 四概念关系
- [x] Demo 1: 基础会话记忆(MemorySaver, 同 thread 跨 invoke 共享 state)
- [x] Demo 2: 跨进程持久化(AsyncSqliteSaver, 重启后对话能继续)+ Time-travel
- [x] Demo 3: 断点续跑(故意失败的工具 → resume 续跑)
- [x] 升级 Python 3.9 → 3.12 + LangGraph 0.6 → 1.1.10 + LangChain 0.3 → 1.2.18

---

## 💡 核心概念:四个名词的关系(本节最重要产出)

四个词经常被混用,实际是**不同层次的东西**:

| 名字 | 是什么 | 例子 | 类比 |
|---|---|---|---|
| **Context** | LLM 单次调用能塞的 token 上限 | DeepSeek V4: 128K | HTTP body 大小限制 |
| **Memory** | 让 agent 表现得记得信息的**思想/目标** | "Agent 应该记得用户名字" | 不是技术,是目标 |
| **Session/Thread** | 一段对话的逻辑边界 | thread_id="wangyue-001" | Spring HttpSession |
| **Checkpoint** | 某 thread 某时刻的 state 物理快照 | SQLite 里一条记录 | session 序列化到 Redis 的具体行 |

### 一句话核心

> **Context 是物理容量;Memory 是策略思想;Session/Thread 是时间边界;Checkpoint 是物理存储格式。**

### 四者的关系图

```
                          ┌─────────────────────────────────┐
                          │     Memory(目标/思想)           │
                          │  "让 agent 表现得记得信息"        │
                          └─────────────┬───────────────────┘
                                        │ 通过...
                ┌───────────────────────┼───────────────────────┐
                │                       │                       │
                ▼                       ▼                       ▼
    ┌──────────────────┐   ┌──────────────────┐    ┌──────────────────┐
    │ 把历史塞 Context  │   │  Vector RAG      │    │  其他实现技术     │
    └────────┬─────────┘   └──────────────────┘    └──────────────────┘
             │ 历史怎么管理?
             ▼
    ┌──────────────────────────────────────────┐
    │  Session / Thread(时间边界)             │
    │  一个 thread_id 圈定"一段对话"           │
    └────────────────┬─────────────────────────┘
                     │ thread 怎么持久化?
                     ▼
    ┌──────────────────────────────────────────┐
    │  Checkpoint(物理存储格式)               │
    │  每个 super-step 一个 state snapshot      │
    │  存储在 Checkpointer(SqliteSaver 等)    │
    └────────────────┬─────────────────────────┘
                     │ 加载时要满足
                     ▼
    ┌──────────────────────────────────────────┐
    │  Context Window(物理容量)               │
    │  从 checkpoint 加载的 messages 必须能装进 │
    └──────────────────────────────────────────┘
```

### Short-term vs Long-term Memory

- **Short-term**: 单次 thread 内的 messages → 用 Checkpointer 实现
- **Long-term**: 跨 thread 的 facts → 用 Store 实现(本节不深入,等需求实际出现再学)

---

## 💡 LangGraph Checkpointer 核心概念(7 条)

### 1. 三种 Checkpointer 选择

| Checkpointer | 用途 | 持久化 |
|---|---|---|
| `MemorySaver` | 开发 / 单进程 demo | ❌ RAM,重启全丢 |
| `SqliteSaver` / `AsyncSqliteSaver` | 本地测试 / 单 server 部署 | ✅ 本地文件 |
| `PostgresSaver` / `AsyncPostgresSaver` | **生产** / 多 worker 横向扩展 | ✅ 数据库 |

API 一致,**生产换 Postgres 只改一行连接字符串**。

### 2. thread_id 是核心抽象

```python
config = {"configurable": {"thread_id": "wangyue-001"}}
```

- 同 thread_id = 同对话(state 共享)
- 不同 thread_id = 隔离对话
- 生产模式: `thread_id = f"{user_id}-{conversation_id}"`

### 3. Super-step 与 Checkpoint 的关系

LangGraph 把执行划分为 **super-step**——每个 tick 调度并执行一组节点。**每个 super-step 边界都创建一个 checkpoint**:

```
START → [super-step 0: llm] → [super-step 1: tools] → [super-step 2: llm] → END
                ↓                       ↓                       ↓
            checkpoint A           checkpoint B           checkpoint C
```

Time-travel 的含义: 可以从 A / B / C 任意一个重启,改 state 后重跑。

### 4. ⭐ Resume 用 `None` 而非新输入(最容易踩的工程坑)

```python
# ❌ 错: 每次都会追加新 user_message 到 messages
result = await app.ainvoke({"messages": [user_msg]}, config=config)

# ✅ 对: 真正的 resume — 告诉 graph 继续未完成的 super-step
result = await app.ainvoke(None, config=config)
```

**Demo 3 第一次跑挂的根因**就是 invoke 时又传了一遍 user input,messages 序列变成 `[user, AI(tool_calls), user]`,DeepSeek API 拒绝(`AIMessage(tool_calls)` 后必须跟 ToolMessage)。

### 5. ⭐ ToolNode 是原子节点,工具级 fault-tolerance 要自己拆节点

```python
# 用 ToolNode: 多个工具一组,任何一个失败整个节点失败
graph.add_node("tools", ToolNode(tools))

# 想要工具级 fault-tolerance: 每个工具独立节点
graph.add_node("get_profile", get_profile_node)
graph.add_node("get_preferences", get_preferences_node)
```

LangGraph 文档说的 "pending writes recovery" 是**不同节点之间**(node A 成功 + node B 失败时,A 的写入保留)。同一个 ToolNode 内多个 tool_call,失败一个 = 整组失败 = 整组结果不进 checkpoint。

### 6. `aget_state(config)` 检测未完成执行

```python
snapshot = await app.aget_state(config)
if snapshot.values and snapshot.next:
    # 有未完成的 checkpoint,可以 resume
    input_data = None
else:
    input_data = {"messages": [user_msg]}
```

**生产模式**: 启动时先看 thread 状态,决定 resume 还是 fresh start。

### 7. 安全:LANGGRAPH_STRICT_MSGPACK=true

LangGraph 文档强调:

> "Set LANGGRAPH_STRICT_MSGPACK=true to restrict checkpoint deserialization to known-safe types, preventing code execution if the database is compromised."

`.env` 里加这一行——production 必备(防止 checkpoint DB 被攻破时反序列化任意 Python 类型导致 RCE)。

---

## 🔧 关键代码(三个 Demo)

### Demo 1: 基础会话记忆(MemorySaver)

```python
from langgraph.checkpoint.memory import MemorySaver

checkpointer = MemorySaver()
app = graph.compile(checkpointer=checkpointer)

config = {"configurable": {"thread_id": "demo-1-conversation"}}

# 第 1 轮: "我叫王玥"
await app.ainvoke({"messages": [{"role": "user", "content": "我叫王玥"}]}, config=config)

# 第 2 轮: "我叫什么?" → ✅ 答"王玥"
await app.ainvoke({"messages": [{"role": "user", "content": "我叫什么?"}]}, config=config)

# 看 state
snapshot = await app.aget_state(config)
for msg in snapshot.values["messages"]:
    print(f"[{msg.__class__.__name__}] {msg.content[:60]}")
```

### Demo 2: 跨进程持久化 + Time-travel(AsyncSqliteSaver)

```python
from langgraph.checkpoint.sqlite.aio import AsyncSqliteSaver

async with AsyncSqliteSaver.from_conn_string("checkpoints.db") as checkpointer:
    app = graph_builder.compile(checkpointer=checkpointer)
    config = {"configurable": {"thread_id": "demo-2-persistent"}}

    # ⭐ 跨进程持久化: 这次跑后, 关掉程序再起新进程, state 仍能恢复
    await app.ainvoke({"messages": [{"role": "user", "content": "我叫王玥"}]}, config=config)

    # Time-travel: 看所有历史 checkpoint
    async for snapshot in app.aget_state_history(config):
        print(f"checkpoint_id: {snapshot.config['configurable']['checkpoint_id']}")
        print(f"next: {snapshot.next}")
        print(f"messages: {snapshot.values.get('messages', [])}")
```

### Demo 3: 断点续跑(正确的 resume 模式)

```python
async def main():
    async with AsyncSqliteSaver.from_conn_string("checkpoints_recovery.db") as checkpointer:
        app = graph_builder.compile(checkpointer=checkpointer)
        config = {"configurable": {"thread_id": "demo-3-recovery"}}

        # ⭐ 关键: 先看有没有未完成的 checkpoint
        snapshot = await app.aget_state(config)
        is_resuming = bool(snapshot.values and snapshot.next)

        if is_resuming:
            print(f"📌 检测到未完成的执行 (下一步: {snapshot.next})")
            input_data = None   # ⭐ None = resume
        else:
            print("🆕 全新对话")
            input_data = {"messages": [{"role": "user", "content": "..."}]}

        result = await app.ainvoke(input_data, config=config)
        print(f"Agent: {result['messages'][-1].content}")
```

**第一次跑(FAIL_PROFILE=1)**: tools 节点抛异常 → checkpoint 停在 `next=('tools',)`,msgs 只有 `[user, AI(tool_calls)]`,**preferences 工具的成功结果也没保留**(ToolNode 原子性)。

**第二次跑(不带 FAIL_PROFILE)**:
- aget_state 检测到 `next=('tools',)`,is_resuming=True
- 传 `None` 让 graph 从 tools 节点继续
- **不重新调 LLM 决策**(checkpoint 已存 AIMessage tool_calls)
- 直接执行 ToolNode → 这次成功 → 进 llm 节点合成最终答案 → END
- Agent 完整答出 profile + preferences 的整合结果

---

## 🚧 踩坑记录

### 坑 1: Python 3.9 不支持 langgraph-checkpoint-sqlite v3.1.0

- **现象**: `langgraph-checkpoint-sqlite v3.1.0 requires Python >=3.10`
- **根因**: LangGraph 1.x 系列要求 Python 3.10+,3.9 已被弃用
- **解决**: 升级 Python 3.12
  ```bash
  rm -rf .venv
  uv venv --python 3.12
  uv sync
  ```
- **教训**: `uv venv` 没有 `--force` 参数,要先 `rm -rf .venv`

### 坑 2: 升级时 venv 没真正切换

- **现象**: `uv python install 3.12` 成功,但跑代码警告路径还是 `.venv/lib/python3.9/...`
- **根因**: 装新 Python 不等于切换 venv,要主动删除并重建 venv
- **教训**: **看警告里 Python 版本路径**就能立刻知道 venv 是否真正升级

### 坑 3: ⭐ Resume 不能用 invoke 一个新输入(API 硬约束)

- **现象**: 第二次跑报 `An assistant message with 'tool_calls' must be followed by tool messages`
- **根因**: 我的 Demo 3 代码每次都传 `{"messages": [user_input]}`,LangGraph **追加**到现有 messages → messages 序列变成 `[user, AI(tool_calls), user]` → DeepSeek API 拒绝
- **修复**: resume 时传 `None`:
  ```python
  await app.ainvoke(None, config=config)
  ```
- **教训**: Resume 的语义是"从断点继续",不是"再发起一次请求"。OpenAI/DeepSeek API 对 messages 序列有硬约束:`AIMessage(tool_calls)` 后**必须**紧跟对应的 ToolMessage

### 坑 4: ⭐ ToolNode 是原子节点(我以为是工具级 fault-tolerance)

- **现象**: profile 工具失败时,preferences 工具的成功结果**也没保留**到 checkpoint
- **根因**: ToolNode 内部并行执行多个工具,但作为 super-step 的**原子操作**。任何工具抛异常 → 整个节点失败 → 整组 result 不进 checkpoint
- **生产建议**: 想要工具级 fault-tolerance → 把每个工具变成独立节点(StateGraph 显式画图)
- **教训**: LangGraph 文档里 "pending writes recovery" 指**不同节点**之间的隔离,不是**同一节点内多个调用**的隔离

### 坑 5: 大版本升级带来 API 不一致风险

- **现象**: Claude Code 升级后包变化:
  - langgraph 0.6.11 → 1.1.10
  - langchain 0.3.x → 1.2.18
  - langchain-deepseek 0.1.4 → 1.0.1
- **风险**: 跨大版本可能有 breaking changes
- **本节实测**: 你 Session 3 + 7 的代码(StateGraph + bind_tools + ainvoke)**全部直接兼容**——核心 API 在 LangGraph 1.x 没变
- **教训**: 用核心 API(StateGraph / ainvoke / bind_tools)的代码升级最稳;用 `prebuilt` 模块(create_react_agent 等)的代码升级风险大

---

## 🎯 一个有意思的"reasoning model 跟 fault-tolerance 的协同"观察

Demo 3 第二次 resume 时,**Agent 没重新调 LLM 去决策"该调哪些工具"**——它直接读 checkpoint 里上次保存的 `AIMessage(tool_calls=[profile, preferences])`,继续从 tools 节点执行。

**生产意义**:
- LLM 调用是最贵的(token 成本 + latency)
- Resume 跳过 LLM 重新决策 = **省钱省时**
- 这是 fault-tolerance 在 production 的真实价值——不止"能恢复",还**恢复得便宜**

如果用 reasoning model(DeepSeek V4-pro / GPT-5):
- 重决策更贵(reasoning_tokens 额外计费)
- Resume 跳过的价值更大

这是 Session 6 讨论 "FallbackModel" 时埋下的一个点——**fault-tolerance + reasoning model = production agent 的成本控制核心**。

---

## 🆚 跟其他框架的对比

| 能力 | LangGraph | OpenAI Agents SDK | Mastra | Pydantic AI |
|---|---|---|---|---|
| 持久化 storage | ✅ Memory/Sqlite/PG | ❌ 没原生 | ✅ LibSQL/PG | ✅ durable execution |
| 跨进程恢复 | ✅ thread_id + checkpointer | ❌ | ✅ | ✅ |
| Time-travel | ✅ get_state_history | ❌ | 部分 | 部分 |
| Resume from checkpoint | ✅ `invoke(None, config)` | ❌ | 看实现 | ✅ |
| 工具级 fault-tolerance | ⚠️ 需自己拆节点(ToolNode 原子) | ❌ | 看实现 | ✅ 部分 |
| 学习曲线 | 中等 | 不支持 | 中等 | 平 |

**LangGraph 的核心差异化**: checkpointer + super-step 边界 + time-travel,这三件事在其他框架要么没有,要么实现得不如 LangGraph 完整。

---

## 📋 Session 9 前置: 直接接入

**Session 9 是 HITL(Human-in-the-Loop): interrupt + resume**——它**100% 依赖 checkpointer**:
- `interrupt()` 在节点中暂停,把 state 持久化到 checkpoint
- 人审批后,用 `Command(resume=...)` 让 graph 从断点继续

你 Session 8 学到的:
- `app.aget_state(config)` 检测未完成 → Session 9 用来"看是否在等待人审批"
- `app.ainvoke(None, config)` resume → Session 9 用来"继续被 interrupt 的执行"
- `aget_state_history` → Session 9 可以审计"人在每个 interrupt 时做了什么决定"

**Session 9 是 Session 8 的直接延伸,不需要新装包**。

---

## 📋 下一步预告

**Session 9: LangGraph Human-in-the-Loop (HITL)**

- 给敏感工具加"人审批"门槛(例如"删除数据"前先停下来等人按确认)
- `interrupt()` 函数 + `Command(resume=...)` 模式
- 实战: 写笔记 / 删笔记前要人审批
- 这是 production agent 必备能力——**reasoning model 自作主张时的安全阀**
- 第三阶段还剩 3 节: HITL → 可观测 → 部署

---

## 相关文件

- [[CLAUDE]] — 学习项目总指令
- [[session-7-langgraph-streaming]] — 上一节(流式响应)
- [[session-9-langgraph-hitl]] — 下一节(占位)
- 代码产出:
  - `code/langgraph-poc/agent_memory_basic.py`(Demo 1: MemorySaver)
  - `code/langgraph-poc/agent_memory_persistent.py`(Demo 2: AsyncSqliteSaver + time-travel)
  - `code/langgraph-poc/agent_memory_recovery.py`(Demo 3: 断点续跑)
  - `code/langgraph-poc/checkpoints.db`(Demo 2 的 SQLite 文件)
  - `code/langgraph-poc/checkpoints_recovery.db`(Demo 3 的 SQLite 文件)
