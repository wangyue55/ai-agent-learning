---
date: 2026-05-11
type: reading-note
tags: [Agent, AI-learning, OpenAI-Agents-SDK, handoff, SDK-pattern, TypeScript, Zod]
project: ai-agent-learning
status: active
---

# Session 4: OpenAI Agents SDK (TS) - SDK 化最小原语派

> 阶段: 第二阶段(横向对比框架) | 时长: ~1h | 日期: 2026-05-11

---

## 🎯 本节目标(回顾)

学的不是"另一个 SDK",而是**对比设计哲学**——LangGraph 的"图派" vs SDK 派,真实差异在哪。

- [x] 跑通路径 A:单 Agent(create_agent 等价物)
- [x] 跑通路径 B:多 Agent + Handoff(本节精髓)
- [x] 体感"SDK 派 vs 框架派"的差异
- [x] 发现 result.state 信息量远超 LangGraph 的 messages
- [x] 形成与 Session 3 (LangGraph) 的完整对比

---

## 💡 学到的核心概念(10 条)

### 1. SDK 派 vs 框架派的设计哲学

| 派别 | 给你的是 | 代表 |
|---|---|---|
| 框架派 | **完整结构**(必须按图来) | LangGraph |
| SDK 派 | **最小原语**(自由组合) | OpenAI Agents SDK |

直观类比:
- 框架派 = Next.js(给你 routing/state 的完整结构,你按结构填)
- SDK 派 = 原生 React + hooks(给你最小积木,你自己搭)

**没有对错**。框架派学习曲线陡但产出统一;SDK 派学习曲线平但**项目代码风格千差万别**。

### 2. handoff 是控制权完全转移,不是工具调用

```typescript
const triageAgent = new Agent({
  handoffs: [readerAgent, analyticsAgent],
});
await run(triageAgent, '...');
// triage 判断后,完全把控制权转给 reader/analytics,自己不再参与
```

**关键区别**:
- `handoff`:triage **退场**,specialist 直接面对用户
- `agent.asTool()`:triage 调 specialist **当工具用**,自己整理回答

**LangGraph 等价物**:supervisor pattern + StateGraph,但要写更多代码。SDK 派这层抽象更直接。

### 3. handoffDescription 决定路由

triage 决定 handoff 给谁时,看的就是各 specialist 的 `handoffDescription`——**等于专家的"自我介绍"**。

```typescript
const readerAgent = new Agent({
  handoffDescription: '专门处理读取笔记、列出笔记目录的请求',
  // ...
});
```

这比工具的 description 更重要——它决定**整个对话的控制权转给谁**。

### 4. Zod schema 一份代码 3 件事

```typescript
parameters: z.object({
  title: z.string().describe('笔记标题'),
})
```

- **TS 类型**:`execute({ title })` 里 title 自动是 string,完全类型安全
- **运行时验证**:model 传错类型自动报错
- **自动生成 JSON Schema**:SDK 自动转给 model 看

对比 Session 2 手写 OpenAI JSON Schema 短 50%,**而且类型自动推断**。

**Java 类比**:像 Spring 的 `@Valid` + `javax.validation`,但运行时类型完全可推断。

### 5. Parallel Tool Calls 默认开启(性能优化)

路径 A 测试 "读一下 Java 教程" 时,model 在一次回复中**同时 request 了 2 个工具**:

```json
"tool_calls": [
  { "function": { "name": "search_notes" } },
  { "function": { "name": "list_notes" } }
]
```

SDK 接到后并行执行。**对比之前**:
- Session 2 (手写): 单步 search,失败后 model 自救
- Session 3 (LangGraph): 串行 search → 失败 → 答
- Session 4 (OpenAI SDK): **并行 search + list**,1 轮搞定

**生产意义**:减少 round-trip,延迟下降。Model 知道"我可以一次请求多个工具"——这是 SDK 派的**性能优化默认值**。

**但**:有依赖关系时 model 自动不并行(比如 search→read→count 链)——这是 LLM 的智能体现,不是 SDK 强制。

### 6. result.state 信息量远超 LangGraph,但嵌套深

| 字段 | 含义 | 生产价值 |
|---|---|---|
| `currentTurn` | 跑了几轮 | 检测无限循环 |
| `originalInput` | 原始输入 | 重放、debug |
| `modelResponses[*].usage` | 每次调用的 token 用量(input/output/**cached**/**reasoning**) | **成本核算** |
| `modelResponses[*].providerData` | 原始 provider 响应(model 实际名、cache 命中、finish_reason) | **深度 debug** |

**意外发现**:你以为用的是 `deepseek-chat`,但 `providerData.model` 显示实际跑的是 `deepseek-v4-flash`——DeepSeek 服务器做了**自动路由**。`prompt_cache_hit_tokens: 640` 说明 prompt 中 640 个 tokens 命中 KV cache,便宜很多。

**取舍**:
- LangGraph: `state["messages"]` **消化过的**,易读但失元信息
- OpenAI Agents SDK: `result.state` 保留 **provider 原始响应**,信息丰富但嵌套深

**没有对错**。production observability(成本核算、错误分析)→ SDK 派更适合;prototype → LangGraph 更轻便。

### 7. Tracing 默认开启 + OpenAI 接入

```
No API key provided for OpenAI tracing exporter. Exports will be skipped
```

SDK 默认上传轨迹到 OpenAI tracing dashboard,但**要 OPENAI_API_KEY**(不是 DeepSeek key)。

**禁用方法**:
```typescript
import { setTracingDisabled } from '@openai/agents';
setTracingDisabled(true);
```

**对比 LangGraph**:需手动接入 LangSmith。OpenAI SDK 是**开箱即用 tracing**——这是它的核心卖点。

### 8. RunState 私有约定:`_` 前缀属性 + JSON 美化

`result.state.currentTurn` 直接访问返回 **undefined**——因为真实属性是 `_currentTurn`,SDK 通过 `toJSON()` 美化才让 JSON.stringify 看到 `currentTurn`。

官方文档明确说:**"To read these properties, use the RunResult instead."**

**最佳实践**:不要访问 `result.state.X`,用 `RunResult` 的公开字段(`finalOutput` / `lastAgent` / `newItems` / `history`)。

### 9. newItems 是 handoff 可视化的最佳方式

`result.newItems` 比 `result.state` 更易用,每个 item 自带类型 + agent 归属:

| RunItem 类型 | 含义 |
|---|---|
| `RunMessageOutputItem` | model 输出消息 |
| `RunHandoffCallItem` | model 决定 handoff |
| `RunHandoffOutputItem` | handoff 完成 |
| `RunToolCallItem` | model 调用工具 |
| `RunToolCallOutputItem` | 工具返回结果 |

**比 LangGraph 的 messages 更结构化**——因为每个 item 自带 agent 归属。

### 10. Start with one agent —— 官方原则

OpenAI 官方文档明确说:**"Start with one agent whenever you can."**

加 specialist 的时机:
- 职责真的有冲突
- prompt 长度过长(单个 agent 啥都管)
- 需要不同 model(specialist 用便宜的)

**多 Agent 的真实好处**:
| 好处 | 解释 |
|---|---|
| 职责清晰 | 工具集精简,system prompt 短,不容易选错工具 |
| 可维护 | 加新功能 = 加新 agent,不改老的 |
| 可观测 | `result.lastAgent.name` 直接告诉谁回答的 |
| 可替换 model | triage 用便宜小模型,specialist 用贵的大模型 |
| 可独立测试 | 每个 specialist 单测 |

**代价**:代码量 2-3 倍 + 设计成本 + 可能延迟增加。

---

## 🆚 与 Session 3 (LangGraph) 的横向对比

| 维度 | LangGraph | OpenAI Agents SDK |
|---|---|---|
| 设计哲学 | 显式图(declarative graph) | 最小原语(minimal primitives) |
| 抽象层次 | State / Node / Edge | Agent / Tool / Handoff |
| 控制流表达 | 拓扑图(环边 = 循环) | run() 内部封装 |
| Tool schema | `@tool` + docstring | `tool()` + Zod |
| Message 可见性 | 一等公民(`state["messages"]`) | 封装在 result.state(嵌套深) |
| 多 Agent 协作 | supervisor + StateGraph | handoff 原语 |
| 控制权转移 | 灵活——supervisor 可一直在 loop | **完全转移**(handoff 退场) |
| Tracing | 需接入 LangSmith | 默认开启,需 OPENAI_API_KEY |
| Parallel tool calls | 需配置 | **默认开启** |
| 适合场景 | 复杂控制流、状态机、并行/合并 | 客服分诊、平面分工 |
| 学习曲线 | 陡(图思维) | 平(对象思维) |
| 代码量 | 中等 | 短 |

**结论**:
- 简单分诊(2-5 个 specialist)→ SDK 派 handoff 更优雅
- 复杂控制流(并行、合并、循环子图)→ LangGraph 更灵活

---

## 🔧 关键代码片段

### common.ts(共享:notes + 5 个 tools + model)

```typescript
import OpenAI from 'openai';
import { tool, OpenAIChatCompletionsModel } from '@openai/agents';
import { z } from 'zod';
import 'dotenv/config';

// === 5 个工具,Zod schema ===
export const readNote = tool({
  name: 'read_note',
  description: '读取指定标题的笔记内容...',
  parameters: z.object({
    title: z.string().describe('笔记标题'),
  }),
  async execute({ title }) {  // ← title 自动是 string
    if (!(title in notes)) {
      return `Error: 笔记 "${title}" 不存在。可用笔记: ${Object.keys(notes).join(', ')}`;
    }
    return notes[title];
  },
});
// ... 其他 4 个工具同理

export const allTools = [getCurrentTime, listNotes, readNote, searchNotes, countWords];

// === DeepSeek model(改 baseURL)===
const deepseekClient = new OpenAI({
  apiKey: process.env.DEEPSEEK_API_KEY,
  baseURL: process.env.DEEPSEEK_BASE_URL,
});

export const model = new OpenAIChatCompletionsModel(deepseekClient, 'deepseek-chat');
```

### 路径 A:agent_single.ts(单 Agent)

```typescript
import { Agent, run, setTracingDisabled } from '@openai/agents';
import { allTools, model } from './common';

setTracingDisabled(true);

const agent = new Agent({
  name: 'Knowledge Assistant',
  instructions: '你是知识管理助手...不要向用户提及具体工具名称。',
  model,
  tools: allTools,
});

const result = await run(agent, '我有哪些笔记?');
console.log(result.finalOutput);
console.log(`[由 Agent "${result.lastAgent?.name}" 回答]`);
```

### 路径 B:agent_handoff.ts(多 Agent + Handoff)

```typescript
import { Agent, run, setTracingDisabled } from '@openai/agents';
import { listNotes, readNote, searchNotes, countWords, model } from './common';

setTracingDisabled(true);

// 专家 1: Reader
const readerAgent = new Agent({
  name: 'Reader',
  handoffDescription: '专门处理读取笔记、列出笔记目录的请求',
  instructions: '你是知识库的阅读专员...',
  model,
  tools: [listNotes, readNote],  // 工具集精简
});

// 专家 2: Analytics
const analyticsAgent = new Agent({
  name: 'Analytics',
  handoffDescription: '专门处理搜索笔记、字数统计等分析类请求',
  instructions: '你是知识库的分析专员。可以先读笔记内容再统计。',
  model,
  tools: [searchNotes, readNote, countWords],  // 工具可重叠(read 也给 Analytics)
});

// Triage(分诊员,不带业务工具)
const triageAgent = new Agent({
  name: 'Triage',
  instructions: '根据用户问题判断该交给哪个专家。直接 handoff,不要自己回答业务问题。',
  model,
  handoffs: [readerAgent, analyticsAgent],  // ← 声明可以 handoff 给谁
});

const result = await run(triageAgent, '...');
console.log(result.finalOutput);
console.log(`[最终由 Agent "${result.lastAgent?.name}" 回答]`);

// 看完整轨迹(handoff 可视化的最佳方式)
for (const item of result.newItems ?? []) {
  const agentName = (item as any).agent?.name ?? '?';
  console.log(`- [${item.type}] (agent: ${agentName})`);
}
```

---

## 🚧 踩坑记录

### 坑 1: tracing 警告"No API key provided for OpenAI tracing exporter"

- **现象**: 每次 run 都打印这个警告
- **根因**: SDK 默认开启 tracing,要 OPENAI_API_KEY(不是 DeepSeek key)上传到 OpenAI dashboard
- **解决**: `setTracingDisabled(true)` 或环境变量 `OPENAI_AGENTS_DISABLE_TRACING=1`
- **教训**: SDK 派默认行为往往**面向 OpenAI 生态**,接入其他 provider 时要注意这些"附加服务"

### 坑 2: result.state.currentTurn 显示 undefined

- **现象**:`console.log(result.state.currentTurn)` 输出 undefined,但 JSON.stringify 能看到 currentTurn = 2
- **根因**: RunState 类的属性是 `_currentTurn` 这种**下划线前缀的私有约定**,但 toJSON 时被美化成 `currentTurn`。直接 `.` 访问拿不到
- **官方说法**:"To read these properties, **use the RunResult instead**"——不要从 state 读,用 RunResult 公开字段
- **解决**: 用 `result.newItems` 或 `result.history` 等公开属性
- **教训**: SDK 设计中 `_` 前缀属性是私有约定,文档里"看见的属性"不一定能直接访问。**JSON.stringify 是 SDK 内部的 toJSON 美化,不是 Object 字段的真实视图**

---

## 🌟 经典案例:Handoff 12 items 教科书

### 测试: `pnpm handoff "AI Agent 设计原则那篇笔记有多少字?"`

12 个 newItems 完美串起 handoff + 多步 ReAct:

| # | Item 类型 | Agent | 含义 |
|---|---|---|---|
| 1 | message_output_item | Triage | Triage 思考+过渡说明 |
| 2 | handoff_call_item | Triage | **Triage 决定 handoff** |
| 3 | handoff_output_item | **?** | **handoff 临界时刻**(无明确归属) |
| 4 | message_output_item | Analytics | Analytics 思考"接下来怎么做" |
| 5 | tool_call_item | Analytics | 调 search_notes |
| 6 | tool_call_output_item | Analytics | search 结果 |
| 7 | message_output_item | Analytics | "找到了,继续" |
| 8 | tool_call_item | Analytics | 调 read_note |
| 9 | tool_call_output_item | Analytics | read 结果 |
| 10 | tool_call_item | Analytics | 调 count_words |
| 11 | tool_call_output_item | Analytics | count 结果 = 69 |
| 12 | message_output_item | Analytics | 最终答案 |

### 4 个值得记住的细节

1. **`agent: ?` 不是 bug**——handoff 临界时刻,Triage 已退场、Analytics 还没接管,SDK 真实反映这个状态
2. **Triage 即使被告知"不要自己回答"也会先说一句过渡话**(item #1)——LLM 边说边做的天性
3. **3 步 ReAct 链:search → read → count** 没有并行——model 自己识别出有依赖关系
4. **每个 tool_call 后都有 message_output_item**——model 在"边想边调",显式推理

---

## 📋 这一节的"基准价值"

本节的 OpenAI Agents SDK 实现是横向对比表第 2 个完成的对照组(LangGraph 是第 1 个)。Session 5 (Mastra) 和 Session 6 (Pydantic AI 速览 + 全局对比) 将在此基础上**继续填充对比表**。

---

## 📋 下一步预告

**Session 5: Mastra (TS) —— TypeScript 原生工程化派**

- TS 圈 2026 最热的 Agent 框架,1.0 已发布
- 核心卖点:**真正的 TS-first 工程化**——类型系统贯穿、一键部署到 Vercel/Cloudflare、内置 RAG/eval/workflow
- 用同样的 5 工具 + 知识管理场景重写
- 重点对比:**Mastra 的 TS 工程思维** vs **OpenAI Agents SDK 的轻量 SDK 思维**
- 第二阶段最后一个深入框架,Session 6 是 Pydantic AI 速览 + 全局对比

**建议至少隔半天**——已经接触图派 + SDK 派两种范式,需要沉淀,免得学第三种范式时混淆。

---

## 相关文件

- [[CLAUDE]] — 学习项目总指令
- [[session-3-langgraph]] — 上一节(LangGraph,框架派的对照组)
- [[session-5-mastra]] — 下一节(占位,完成后回填)
- 代码产出:
  - `code/openai-agents-poc/common.ts`
  - `code/openai-agents-poc/agent_single.ts`(路径 A)
  - `code/openai-agents-poc/agent_handoff.ts`(路径 B)
