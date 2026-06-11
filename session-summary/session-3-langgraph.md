---
date: 2026-05-11
type: reading-note
tags: [Agent, AI-learning, LangGraph, framework, declarative, Python]
project: ai-agent-learning
status: active
---

# Session 3: LangGraph (Python) - 显式图/状态机派

> 阶段: 第二阶段(横向对比框架) | 时长: ~1h | 日期: 2026-05-11

---

## 🎯 本节目标(回顾)

第一次接触框架。不学"另一种 SDK",学**思维转换**——从手写 loop 切到声明式 Graph。

- [x] 理解 LangGraph 的核心抽象(State / Node / Edge)
- [x] 跑通路径 A(create_agent 快速通路)
- [x] 跑通路径 B(StateGraph 手动构图)
- [x] 体感"两级 API"设计的价值
- [x] 与 Session 2 手写代码横向对比

---

## 💡 学到的核心概念(9 条)

### 1. 范式转换:从命令式 loop 到声明式图

Session 2 你写 `for (let iter = 0; iter < 10; iter++)`——**命令式**,你告诉计算机"怎么循环"。

LangGraph 里循环**整个消失了**:

```python
graph.add_edge("tools", "llm")  # ← 这一行就是循环
```

你没写循环,但运行时就是循环——因为**循环变成了图的拓扑结构**,引擎扫描图、遇到环边就回流。这是**声明式**:你描述"什么样子",引擎决定"怎么跑"。

**背后思想**:LangGraph 借鉴 Apache Beam + Pregel,把**控制流从代码变成数据结构**。

**意义**:声明式让 Agent 可以被**可视化、序列化、debug、time-travel**——这些手写 loop 做不到。

**Java 类比**:像从手写 `synchronized` 锁 → 用 `ConcurrentHashMap` 这种数据结构封装并发。控制变成结构。

### 2. LangGraph 的两级 API

| API                          | 层级               | 适用场景                |
| ---------------------------- | ---------------- | ------------------- |
| `create_agent(model, tools)` | 高层(LangChain v1) | 标准 ReAct,1 行出 Agent |
| `StateGraph(MessagesState)`  | 低层               | 复杂控制流、定制节点          |

**设计哲学**:Start high, drop low when needed。

**`create_agent` 已替代 `create_react_agent`**(后者 deprecated 但仍可用)。

### 3. State 是 LangGraph 真正的杀手锏

不只是"代码量减少"。**State 这层抽象**让以下场景成为可能:

- **持久化** —— State 序列化到数据库(checkpointer)
- **断点续跑** —— 某节点挂了,重启从挂掉处继续,messages 不丢
- **时间旅行** —— 回放到任意中间状态,改 state 重新执行(debug 神器)
- **HITL** —— 在某节点 interrupt,等用户输入,继续执行
- **多 Agent 协作** —— 不同 Agent 共享/隔离 state

**手写 loop 做不到这些**,因为没有"全局可观测的 state 对象"——messages 数组是局部变量。

第三阶段(Session 7-11)会专门讲这些。

### 4. Node 是纯函数,返回的是 State 的"局部更新 patch"

```python
def call_llm(state: MessagesState) -> dict:
    response = model_with_tools.invoke(state["messages"])
    return {"messages": [response]}   # ← 不是替换,是 patch
```

**反直觉点**:`return {"messages": [response]}` 不是"用这个数组**替换**所有 messages",而是"把它**追加**到 messages"——因为 `MessagesState.messages` 字段配了 `add_messages` reducer,合并规则就是 append。

**Java 类比**:像 Redux/MobX 的 reducer——state 变更是函数式的,reducer 决定怎么合并。

### 5. 条件边 = 路由函数

```python
def should_continue(state):
    if state["messages"][-1].tool_calls:
        return "tools"
    return END
```

**关键**:函数返回值不是数据,而是**下一个节点的名字**(或 `END`)。引擎拿这个值去 `add_conditional_edges` 的 mapping 查"该走哪条边"。

**这就是声明式控制流**:从 `if (tool_calls) { /* do */ } else { return }` 变成"返回字符串,引擎来路由"。

### 6. 环边 = 循环

```python
graph.add_edge("tools", "llm")  # ← 循环本身
```

这是 LangGraph 思维的**精髓时刻**。你没写循环关键字,但图里有环就是循环。

### 7. @tool 装饰器:docstring 自动转 description

```python
@tool
def read_note(title: str) -> str:
    """读取指定标题的笔记内容。当用户想看某篇笔记具体内容时使用。

    Args:
        title: 笔记标题
    """
    ...
```

- 函数本身就是工具实现
- **docstring 自动成为 description**(model 看的)
- 参数类型注解(`title: str`)自动转 JSON Schema
- 比 Session 2 的 TS 手写 schema **省 70% 代码**

**Java 类比**:像 Spring 的 `@RestController`——一个注解把 method 变成 HTTP endpoint;LangChain 把 method 变成"LLM 可调用的工具"。

### 8. Model 行为不受框架影响

对比 Session 2 同样的"AI Agent 设计原则那篇笔记有多少字"测试:
- Session 2(手写): 多步链 search → read → count
- Session 3(LangGraph): **完全相同**的多步链

**因为 model 没变,变的只是包它的代码**。这印证了 Session 1 的核心认知:Agent 能力 = model + 工具集,**不来自框架**。

框架的价值是**工程组织**——让你**少写代码**,但**不会让 model 更聪明**。

### 9. LangChain 的对象化包装

输出里 messages 不再是原始 dict,而是:
- `HumanMessage` (对应 `{role: 'user'}`)
- `AIMessage` (对应 `{role: 'assistant'}`)
- `ToolMessage` (对应 `{role: 'tool'}`)

**好处**:类型安全、IDE 智能提示、序列化标准化、统一 API。
**代价**:耦合到 LangChain 生态,switch 框架需要适配。

**Java 类比**:像 Spring 把 raw JSON 包成 `ResponseEntity`——多了一层但工程化更好。

---

## 🆚 与 Session 2 的对比(本节最有价值的产出)

| 维度          | Session 2 手写 (TS)                | LangGraph (Python)                  |
| ----------- | -------------------------------- | ----------------------------------- |
| 控制流         | 命令式 `for` 循环                     | 声明式图边                               |
| Tool schema | 手写 OpenAI 格式 JSON                | `@tool` 装饰器 + docstring             |
| Message 类型  | 原始 dict                          | LangChain Message 对象                |
| 终止判断        | `if (!tool_calls) return`        | 路由函数返回 `END`                        |
| 工具执行        | 手写 try/catch + push tool message | `ToolNode` 内置                       |
| 核心代码量       | ~80 行 loop                       | 1 行(create_agent)/ 20 行(StateGraph) |
| 灵活性         | 完全自由                             | 节点级 / 边级修改                          |
| 持久化         | ❌                                | ✅ checkpointer                      |
| 流式          | ❌                                | ✅ `graph.stream()`                  |
| HITL        | ❌                                | ✅ interrupt                         |
| 跨语言互操作      | TS 独立                            | LangGraph 也有 JS 版,但 Python 生态强      |
| 学习曲线        | 平                                | 陡(但回报高)                             |
| 调试          | console.log                      | LangSmith 可视化 trace                 |

---

## 🧭 何时用哪一层?判断框架

| 场景 | 推荐层 |
|---|---|
| 标准 ReAct(一个 model + 一组 tools) | `create_agent` |
| 多 model 路由(supervisor 分发任务给不同 worker agent) | `StateGraph` |
| 并行节点执行(同时跑 2 个 tool/子任务) | `StateGraph` |
| HITL(某步人审批) | `StateGraph` + `interrupt` |
| 持久化 / 断点续跑 | 任意层 + checkpointer |
| 子图嵌套(subgraph) | `StateGraph` |
| 不确定 | 从 `create_agent` 起步,需要时降到 `StateGraph`(平滑迁移) |

**原则**:Start high, drop low when needed.

---

## 🔧 关键代码片段

### common.py(共享代码——notes、5 个 tools、model)

```python
import os
import json
from datetime import datetime
from dotenv import load_dotenv
from langchain_core.tools import tool
from langchain_openai import ChatOpenAI

load_dotenv()

notes = { ... }  # 同 Session 2

@tool
def read_note(title: str) -> str:
    """读取指定标题的笔记内容。当用户想看某篇笔记具体内容时使用。

    Args:
        title: 笔记标题
    """
    if title not in notes:
        available = ", ".join(notes.keys())
        return f'Error: 笔记 "{title}" 不存在。可用笔记: {available}'
    return notes[title]

# ... 其他 4 个工具同理

tools = [get_current_time, list_notes, read_note, search_notes, count_words]

model = ChatOpenAI(
    model="deepseek-chat",
    api_key=os.environ["DEEPSEEK_API_KEY"],
    base_url=os.environ["DEEPSEEK_BASE_URL"],
)
```

### 路径 A:agent_simple.py(create_react_agent 兜底)

```python
from langgraph.prebuilt import create_react_agent as create_agent
from common import model, tools

agent = create_agent(model, tools)

# 调用
result = agent.invoke({"messages": [{"role": "user", "content": "..."}]})
```

### 路径 B:agent_graph.py(StateGraph 手动构图)

```python
from langgraph.graph import StateGraph, START, END, MessagesState
from langgraph.prebuilt import ToolNode

model_with_tools = model.bind_tools(tools)

def call_llm(state: MessagesState) -> dict:
    response = model_with_tools.invoke(state["messages"])
    return {"messages": [response]}  # patch,不是替换

def should_continue(state: MessagesState) -> str:
    if state["messages"][-1].tool_calls:
        return "tools"
    return END

graph = StateGraph(MessagesState)
graph.add_node("llm", call_llm)
graph.add_node("tools", ToolNode(tools))
graph.add_edge(START, "llm")
graph.add_conditional_edges("llm", should_continue, {"tools": "tools", END: END})
graph.add_edge("tools", "llm")  # ← 这一行就是循环

app = graph.compile()
```

### 关键 API 速查

| API | 作用 |
|---|---|
| `@tool` | 把普通函数变成 LLM 可调用工具(docstring → description) |
| `model.bind_tools(tools)` | 绑定 tools 到 model(一次绑定,后续 invoke 不用再传) |
| `MessagesState` | 内置 state schema,含 messages 字段 + add_messages reducer |
| `StateGraph(schema)` | 构图入口 |
| `add_node(name, fn)` | 加节点(节点 = 接 state,返回 state patch) |
| `add_edge(from, to)` | 普通边(固定路由) |
| `add_conditional_edges(from, router_fn, mapping)` | 条件边(动态路由) |
| `ToolNode(tools)` | 内置工具执行节点,自动解析 args + 执行 + 封装 ToolMessage |
| `graph.compile()` | 编译成可执行 graph |
| `app.invoke({"messages": [...]})` | 同步执行 |
| `app.stream(...)` | 流式执行(Session 7 会用) |

---

## 🚧 踩坑记录

### 坑 1: `from langchain.agents import create_agent` ImportError

- **现象**: `ImportError: cannot import name 'create_agent' from 'langchain.agents'`
- **根因**: 装的 LangChain 版本里没有这个 API,可能是版本未升级到 1.0,或 `create_agent` 在不同子包路径
- **解决**: 用兜底方案
  ```python
  from langgraph.prebuilt import create_react_agent as create_agent
  ```
  `create_react_agent` 是 v0 时代的 API,被 deprecate 但 v1 仍可用
- **教训**:
  1. 框架版本变化快,deprecate 警告要重视但**deprecated API 通常还能跑一段时间**
  2. `import X as Y` 是 Python 别名,可以避免改其他代码

### 坑 2: macOS 系统 Python 3.9 + LibreSSL 警告

- **现象**:
  ```
  NotOpenSSLWarning: urllib3 v2 only supports OpenSSL 1.1.1+,
  currently the 'ssl' module is compiled with 'LibreSSL 2.8.3'
  ```
- **根因**: macOS 自带 Python 3.9 用 LibreSSL 编译(苹果选择不用 OpenSSL),urllib3 v2 要求 OpenSSL 1.1.1+
- **影响**: **不影响功能**,只是警告
- **为什么会用 Python 3.9?** `uv init` 默认用项目当前的 venv,venv 基于系统 Python。uv 能管 Python 版本但不会自动切
- **未来如需升级**:
  ```bash
  uv python install 3.12
  uv venv --python 3.12 --force
  uv sync
  ```
- **教训**: macOS 上 Python 默认是老版本,正式项目要主动指定新版本

### 坑 3(意外发现): LangChainPendingDeprecationWarning

- **现象**:
  ```
  LangChainPendingDeprecationWarning: The default value of `allowed_objects` will change...
  ```
- **影响**: 无害,只是预警未来 API 变更
- **教训**: LangChain/LangGraph 是快速演进的框架,deprecate 警告随时可能出现。生产代码应该定期跟进版本

---

## 🌟 经典案例:三步链式调用

### 测试: `uv run python agent_simple.py "AI Agent 设计原则那篇笔记有多少字?"`

Model 自己规划的 4 步轨迹:

| Step | 节点 | 内容 |
|---|---|---|
| [0] HumanMessage | (输入) | AI Agent 设计原则那篇笔记有多少字? |
| [1] AIMessage | call_llm | content: "让我先找到这篇笔记。" + tool_calls: search_notes("AI Agent 设计原则") |
| [2] ToolMessage | tools | ["AI Agent 设计原则"] |
| [3] AIMessage | call_llm | content: "找到了!" + tool_calls: read_note("AI Agent 设计原则") |
| [4] ToolMessage | tools | 核心框架由 Planning、Memory、Tool Use... |
| [5] AIMessage | call_llm | tool_calls: count_words(...) |
| [6] ToolMessage | tools | 69 |
| [7] AIMessage | call_llm | "《AI Agent 设计原则》这篇笔记共有 69 个字..." (无 tool_calls,END) |

**关键观察**:
1. Model 选 `search_notes` 而不是直接 `read_note`——defensive call 策略,和 Session 2 完全一致
2. **三次工具调用接力**,model 自己规划顺序
3. 对比 Session 2 同样测试,**行为一模一样**——证明"框架不影响 model 行为,只组织代码"

---

## 📋 下一步预告

**Session 4: OpenAI Agents SDK (TS) —— SDK 化最小原语派**

- 切回 TypeScript
- 学的不是"另一个框架",而是 **SDK 派** vs **框架派** 的对比:
  - **框架派**(LangGraph): 给你完整结构和抽象,你填空
  - **SDK 派**(OpenAI Agents SDK / Anthropic Claude Agent SDK): 给你最小原语,你自由组合
- 重点对比: **handoff** 这个独特概念 —— Agent 之间怎么传递控制权(多 Agent 系统的核心)
- 同样的 5 工具 + 知识管理场景重写
- 这一节后才能体会到"两种设计哲学"的真实差异 —— LangGraph 的图 vs SDK 的对象

**建议至少隔半天**让 LangGraph 的图思维沉淀,否则学 SDK 派会"两种范式打架"。

---

## 相关文件

- [[CLAUDE]] — 学习项目总指令
- [[session-2-agent-extended]] — 上一节(手写 Agent 扩展,本节的对照组)
- [[session-4-openai-agents-sdk]] — 下一节(占位,完成后回填)
- 代码产出:
  - `code/langgraph-poc/common.py`
  - `code/langgraph-poc/agent_simple.py`(路径 A)
  - `code/langgraph-poc/agent_graph.py`(路径 B)
