---
date: 2026-05-11
type: reading-note
tags: [Agent, AI-learning, Pydantic-AI, framework-comparison, reasoning-models, stage-2-summary]
project: ai-agent-learning
status: active
---

# Session 6: Pydantic AI 速览 + 第二阶段全局横向对比

> 阶段: 第二阶段(横向对比框架)**收尾** | 时长: ~1h | 日期: 2026-05-11

---

## 🎯 本节目标(回顾)

- [x] Pydantic AI 速览(不写代码,纵观)
- [x] 形成 4 个框架的完整对比表
- [x] 决策树:不同业务场景 → 选哪个
- [x] 第三阶段框架选择(最终选 LangGraph)
- [x] 深度问答: Reasoning 模型时代的框架选择新维度

---

## 💡 Pydantic AI 核心特点(速览精华)

### 出身

由 **Pydantic 团队**亲自出品。Pydantic 库已是 OpenAI SDK / Anthropic SDK / Google ADK / LangChain / LlamaIndex 的**底层校验层**。
> "Why use the derivative when you can go straight to the source?"

2026.05 最新 v1.91.0,16.5k+ stars,production-ready。

### 核心哲学: Rust 风格的"if it compiles, it works"

类型一直贯彻到底:
- 工具参数 → 函数签名直接当 schema
- 工具返回 → 函数返回类型校验
- Agent output → `output_type=PydanticModel` 强制结构化
- Dependencies → `Agent[DepsType, OutputType]` 全程类型推断
- Evals → 类型化的 test case

### 极简代码示例(对照知识管理场景)

```python
from pydantic_ai import Agent
from pydantic_ai.models.openai import OpenAIChatModel
from pydantic_ai.providers.deepseek import DeepSeekProvider

model = OpenAIChatModel('deepseek-chat', provider=DeepSeekProvider())
agent = Agent(model, instructions='你是知识管理助手...')

@agent.tool_plain
def read_note(title: str) -> str:
    """读取指定标题的笔记内容。"""
    if title not in notes:
        return f'Error: 笔记 "{title}" 不存在...'
    return notes[title]

result = agent.run_sync('AI Agent 设计原则那篇笔记有多少字?')
print(result.output)
```

**最少代码量**。`@agent.tool_plain` 装饰器内部:
- 函数签名 → input schema
- 类型注解 → JSON Schema
- docstring 第一行 → tool description
- docstring 参数说明 → 参数 description

### 已知坑(2026 Q2,GitHub issue #5193)

- Pydantic AI 用 `output_type` 时自动加 `tool_choice='required'`
- DeepSeek V4(v4-flash / v4-pro)的 thinking mode 不支持这个
- **Workaround**: 用 `deepseek-chat` 别名(实际路由到 v4-flash non-thinking)
- 此别名在 **2026-07-24** sunset,届时需要等 patch

---

## 🆚 4 个框架全局横向对比表(本节核心产出)

### A. 基础设计

| 维度 | LangGraph | OpenAI Agents SDK | Mastra | Pydantic AI |
|---|---|---|---|---|
| 设计哲学 | 显式图 | 最小原语 | 全家桶 | 类型轻量 |
| 主语言 | Python | TS / Python | TS | Python |
| 抽象核心 | State/Node/Edge | Agent/Tool/Handoff | Mastra/Agent/Tool | Agent + RunContext |
| 学习曲线 | 陡 | 平 | 中(快速演进期易坑) | 平(Pydantic 用户秒上手) |
| 代码量(同需求) | 中 | 短 | 中 | **最短** |
| GitHub stars(2026.05) | ~17k | ~10k | ~22k+ | ~16.5k |
| 商业模式 | LangSmith SaaS | OpenAI 生态 | Mastra Cloud | Logfire SaaS |

### B. 工具与控制流

| 维度 | LangGraph | OpenAI SDK | Mastra | Pydantic AI |
|---|---|---|---|---|
| Tool schema 来源 | docstring | Zod | Zod + outputSchema | **函数签名直接** |
| 默认 parallel tool | 串行 | 并行 | 看 model | 并行 |
| 默认 max steps | 25 | ~∞ | **5** ⚠️ | 50 |
| Multi-agent 协作 | supervisor + StateGraph | handoff 原语 | agent network | 子 agent + delegation |
| HITL 内置 | ✅ interrupt | ✅ 部分 | ✅ tool approval | ✅ require_approval |

### C. State + Observability

| 维度 | LangGraph | OpenAI SDK | Mastra | Pydantic AI |
|---|---|---|---|---|
| Messages 可见性 | 一等公民 | 嵌套深 | result.steps 最丰富 | result.all_messages() |
| Reasoning text 暴露 | ❌ 手动取 | 部分(只 token 数) | ✅ 完整文本 | ✅ ThinkingPart 一等公民 |
| Checkpointer | ✅ SqlSaver/PG | ❌ | ✅ LibSQL/PG | ✅(durable execution) |
| Time-travel debug | ✅ | ❌ | 部分 | 部分 |
| Tracing | LangSmith(SaaS) | OpenAI dashboard | 本地 Studio | **Logfire(OTel,可自部署)** |
| OTel 原生支持 | 部分 | ❌ | 部分 | ✅ **原生** |

### D. Production 特性

| 维度 | LangGraph | OpenAI SDK | Mastra | Pydantic AI |
|---|---|---|---|---|
| Streaming | ✅ astream | ✅ stream | ✅ stream | ✅ + 结构化 streaming |
| 结构化输出 | 通过工具 | 通过工具 | structuredOutput | **output_type Pydantic 强制** |
| Prompt caching | 看接入 | 自动 | 自动 | 看 provider |
| Durable execution | checkpointer | ❌ | 看部署 | ✅ Temporal/DBOS/Prefect 原生 |
| MCP 支持 | ✅ | ✅ | ✅ | ✅ |
| A2A 协议 | 实验 | ❌ | 实验 | ✅ 原生 |
| **FallbackModel** | ❌ | ❌ | ❌ | ✅ **独家** |

### E. 稳定性

| 维度 | LangGraph | OpenAI SDK | Mastra | Pydantic AI |
|---|---|---|---|---|
| API 稳定性 | 高(v1+) | 高 | **中**(快速演进) | 高(v1.91+) |
| 文档/代码一致性 | 高 | 高 | **中** | 高 |
| Breaking change 频率 | 低 | 低 | **中-高** | 低 |
| 实战踩坑数量(本学习项目) | 2 | 2 | **6** | 1 |

---

## 🌟 Reasoning 模型时代的框架选择新维度(本节最深问答)

Reasoning model(GPT-5 reasoning / Claude extended thinking / DeepSeek v4-pro / R1)是 2026 game changer。在 21 个评估维度上,**新增 4 个专门维度**:

### 维度 22:Reasoning text 暴露(**最重要**)

不暴露 text = debug 时不知道 model 为什么这么决策。

| 框架 | 暴露能力 |
|---|---|
| LangGraph | ❌ 手动取 `AIMessage.additional_kwargs.get('reasoning_content')` |
| OpenAI SDK | 部分(usage 有 token 数,text 要 raw 提取) |
| Mastra | ✅ `result.steps[i].reasoningText` |
| Pydantic AI | ✅ `ThinkingPart` 一等公民 |

**Reasoning model 时代不暴露 text 的框架几乎不可用于 production debug**。这一维度可能反转之前的偏好。

### 维度 23:`reasoning_effort` 控制

不同任务对 reasoning 深度需求不同。低延迟用 `low`,复杂推理用 `high`。

各框架都支持。Pydantic AI 的 `ModelSettings` 类型化最好(IDE 自动补全可选值)。

### 维度 24:FallbackModel(降级策略)

Reasoning model 可能超时 / 调用失败 / 成本过高,**需要降级到普通 model**:

| 框架 | FallbackModel |
|---|---|
| LangGraph | ❌ 自己写 try-catch + 重构 graph |
| OpenAI SDK | ❌ 自己 wrap |
| Mastra | ❌ 自己实现 |
| **Pydantic AI** | ✅ **`FallbackModel` 开箱即用**(独家) |

> "By default, fallback triggers on ModelAPIError. This behavior is controlled by the fallback_on parameter."

**这是 reasoning model 时代 Pydantic AI 的杀手锏**。

### 维度 25:Tool 跳过监控(reasoning 时代新坑)

Session 5 见过:deepseek-v4-pro 跳过 count_words 自己数字数。**生产环境是 bug 来源**——"为什么工具调用率突然下降?"

需要监控:
- "工具被跳过"事件
- 区分"工具未被申请" vs "工具调用失败"

**目前所有框架都不完善**。reasoning model 时代的新坑。

### 对 LangGraph 深耕的实际影响

- **好消息**: reasoning text 暴露可自己写 5 行代码提取,不是 blocker
- **坏消息**: 没 FallbackModel,需要自己写"reasoning 失败 → 切普通 model"的逻辑

**Session 7-11 策略**:
- 默认用 `deepseek-chat`(非 reasoning),LangGraph 行为最稳,作为对比基准
- **Session 11(部署)做一个 reasoning model + fallback + 工具跳过监控的小 demo**,生产实战压轴

---

## 🧭 决策树(我该选哪个?)

### 按业务场景

```
你的业务是什么样?
├─ 简单 ReAct(单 agent + 一组工具)
│   ├─ TS 团队 → OpenAI Agents SDK
│   └─ Python 团队 → Pydantic AI
│
├─ 多 agent 分诊(分诊员 → 专家)
│   ├─ 标准模式(2-5 个专家) → OpenAI Agents SDK(handoff)
│   └─ 复杂动态路由 → LangGraph(StateGraph)
│
├─ 复杂控制流(并行/合并/子图/循环)
│   └─ LangGraph(唯一选择)
│
├─ 长任务 + 断点续跑 + HITL
│   ├─ 工程上能接 Temporal/DBOS → Pydantic AI(durable)
│   └─ 单机够用 → LangGraph + checkpointer + SQLite
│
├─ Reasoning model + 需要 fallback
│   └─ Pydantic AI(FallbackModel 独家)
│
├─ 严苛结构化输出(JSON 字段精确)
│   └─ Pydantic AI(output_type 强制)
│
├─ 全栈 TS + Next.js + 自部署
│   └─ Mastra(等它稳定后)
│
└─ Prototype / 不确定 → 从 OpenAI Agents SDK 起步
```

### 按团队类型

```
├─ 全栈 TS / React / Next.js → OpenAI SDK 或 Mastra
├─ Python / ML 团队 → Pydantic AI 或 LangGraph
├─ 混合团队 → LangGraph(Python + TS 版都有)
└─ Java/Spring 背景转 AI(WangYue 你)→ LangGraph(显式编排 ≈ Spring DSL)
```

### 第三阶段(Session 7-11)深耕的选择

**最终选: LangGraph** ✅

理由:
1. **最稳定**(API、文档、生态)
2. **最通用**(图派 = 学完能理解其他框架的所有概念)
3. **生产部署最成熟**(checkpointer/HITL/time-travel)
4. **Java 背景适配最好**(显式编排思维 ≈ Spring DSL)
5. **第三阶段 5 个主题在 LangGraph 全是一等公民**(流式/持久化/HITL/可观测/部署)

不选 Mastra: 6 个踩坑已暴露稳定性问题,持续踩坑会拖累节奏
不选 Pydantic AI: 适合"已懂 Pydantic 的 Python 工程师",WangYue 先学图思维更通用
不选 OpenAI SDK: 持久化/HITL 不是一等公民

---

## 🌐 第二阶段总结(Session 3-6 全景)

| Session | 范式 | 核心收获 |
|---|---|---|
| 3 | 图派(LangGraph) | 循环消失成图边,State/Node/Edge 抽象 |
| 4 | SDK 派(OpenAI Agents SDK) | 最小原语 + handoff + parallel tool |
| 5 | 全家桶(Mastra) | 一站式但快速演进的代价 + reasoning model 跳工具发现 |
| 6 | 类型化(Pydantic AI) | 函数签名即 schema,Rust 风格 |

### 认知演进(Session 1 → 6)

1. **Session 1**: Agent 能力 = model + 工具集,**框架不让 model 更聪明**
2. **Session 5 升华**: 但框架**影响生产环境的成本/延迟/可观测性/可控性**
3. **Session 6 升华**: 选框架的真正决策依据是"我的业务/团队/Session 7-11 主题最匹配哪个",**不是"哪个最流行"**

### 一句话总结第二阶段

> **框架不是越多越好,而是越匹配你的需求越好。先想清楚要什么,再去评估框架。**

---

## 🔧 关键代码片段(Pydantic AI 参考)

未跑通,但作为参考代码:

```python
# pyproject.toml: uv add pydantic-ai
from pydantic_ai import Agent
from pydantic_ai.models.openai import OpenAIChatModel
from pydantic_ai.providers.deepseek import DeepSeekProvider

model = OpenAIChatModel('deepseek-chat', provider=DeepSeekProvider())

agent = Agent(
    model,
    instructions='你是知识管理助手,不要向用户提及具体工具名称。'
)

@agent.tool_plain
def read_note(title: str) -> str:
    """读取指定标题的笔记内容。"""
    # implementation...

# FallbackModel 示例(reasoning model 时代杀手锏)
from pydantic_ai.models.fallback import FallbackModel
reasoning_model = OpenAIChatModel('deepseek-v4-pro', provider=DeepSeekProvider())
chat_model = OpenAIChatModel('deepseek-chat', provider=DeepSeekProvider())
agent_with_fallback = Agent(FallbackModel(reasoning_model, chat_model))
```

---

## 🚧 踩坑记录(本节)

### 坑 1: Pydantic AI + DeepSeek V4 的 tool_choice='required' 不兼容

- **现象**: GitHub issue #5193,使用 `output_type` 时报 `deepseek-reasoner does not support this tool_choice`
- **根因**: DeepSeekProvider 把 V4 默认走 reasoner 端点(thinking mode),不支持强制 tool_choice
- **解决**:
  - 短期: 用 `deepseek-chat` 别名(实际路由到 v4-flash non-thinking)
  - 长期: 等 PR fix 把 V4 加入 `supports_thinking` profile
- **教训**: **新 model + 新框架的组合是踩坑高发地**,生产前必须实测

---

## 📋 下一步: 第三阶段 Session 7

**框架选定: LangGraph** ✅

Session 7-11 主题待定,可能的安排:
- Session 7: 流式响应(astream + token-level streaming)
- Session 8: 持久化与断点续跑(Checkpointer + SqlSaver)
- Session 9: Human-in-the-loop(interrupt + resume + Studio)
- Session 10: 可观测性(LangSmith / 自建日志 / OTel)
- Session 11: 部署(LangGraph Platform / 自部署 / **reasoning model + fallback 实战**)

每节 1 小时。**实战载体仍是知识管理 Agent**——把 Session 3 的 LangGraph 版本逐步升级到 production-ready。

---

## 相关文件

- [[CLAUDE]] — 学习项目总指令
- [[session-5-mastra]] — 上一节(全家桶派对照组)
- [[session-7-langgraph-streaming]] — 下一节(占位)
- 代码产出: 无(本节速览,未写代码)

---

## 🎉 第二阶段正式结束

到此完成 6 个 session:
- ✅ 4 种主流 Agent 框架的完整心智模型
- ✅ 21 + 4 个评估维度的方法论
- ✅ 决策树(场景 / 团队 / reasoning model)
- ✅ 选定 Session 7-11 深耕框架(LangGraph)

下次启动: **"继续 Session 7"** → 进入第三阶段生产化深耕
