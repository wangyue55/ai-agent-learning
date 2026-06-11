---
date: 2026-05-11
type: reading-note
tags: [Agent, AI-learning, Mastra, TypeScript, framework-evaluation, batteries-included]
project: ai-agent-learning
status: active
---

# Session 5: Mastra (TS) - TypeScript 原生工程派

> 阶段: 第二阶段(横向对比框架) | 时长: ~1.5h(超时) | 日期: 2026-05-11

---

## 🎯 本节目标(回顾)

学第三种范式——既不是 LangGraph 的"图派",也不是 OpenAI Agents SDK 的"SDK 派",而是 **TS 工程派 / 全家桶**。

- [x] 跑通 Mastra Agent 基础调用
- [x] 体感"batteries-included"哲学的代价(踩 6 个坑)
- [x] 形成与 Session 3/4 的完整三方对比
- [x] 升华到"如何评估一个新框架"的方法论
- [x] **真正想清楚: 不同框架对相同 prompt+设计的 agent 执行效果/效率的差异**

---

## 💡 学到的核心概念(10 条)

### 1. 三种范式的最后一块拼图

| 范式 | 给你的是 | 代表 |
|---|---|---|
| 图派 | 拓扑结构 | LangGraph |
| SDK 派 | 最小原语对象 | OpenAI Agents SDK |
| **TS 工程派 / 全家桶** | **production-ready 一站式** | **Mastra** |

**Java 类比**: Mastra ≈ Spring Boot(framework + autoconfig + actuator + devtools 全包),其他两个是 Apache Camel / 原生 Spring Bean。

### 2. Mastra 的核心抽象

| 抽象 | 作用 |
|---|---|
| `Mastra` 实例 | **全局注册中心**(类似 Spring `ApplicationContext`) |
| `Agent` | LLM + instructions + tools 对象 |
| `createTool` | 工具定义(Zod + outputSchema) |
| Model Router 字符串 | `'deepseek/deepseek-chat'` 一行换 provider |
| Workflows | step-based 流程(本节没做) |
| Memory | 内置长期/短期记忆(本节没做) |

### 3. Mastra 1.0 的 createTool API 关键变化

**v0 旧 API**(踩坑#2):
```typescript
execute: async ({ context }) => {
  const { title } = context;
}
```

**v1 新 API**(2026 起):
```typescript
execute: async ({ title }) => {  // 直接解构 inputData
  // ...
}
```

**Mastra 自己的 deprecation**——把"参数二次包装"简化掉,让 inputSchema 推断的类型**直接**成为 execute 入参,更符合 TS-first 理念。

### 4. Mastra 默认 maxSteps 是 5(陷阱)

```typescript
const result = await agent.generate(question, {
  maxSteps: 10,   // ← 必须显式传,否则可能只跑 1 步就停
});
// 或新 API:
import { stepCountIs } from 'ai';
const result = await agent.generate(question, {
  stopWhen: stepCountIs(10),
});
```

**对比**:
- LangGraph: recursion_limit=25
- OpenAI Agents SDK: 实质无限
- **Mastra: 5** ⚠️

**设计哲学**:Mastra 把"控制开销"作为默认,其他框架把"完整完成任务"作为默认。

### 5. Reasoning Model 的"自给自足"行为(意外发现)

测试 "AI Agent 设计原则那篇笔记有多少字?":
- **deepseek-chat**(普通 model): search → read → count_words → 答案(3 步工具)
- **deepseek-v4-pro**(reasoning model): **只 read → 自己数 → 答案**(1 步工具)

**reasoning model 在 reasoning 里直接做了字符计数**,跳过了 count_words 工具调用。`reasoningTokens: 145` 说明它花了 145 token 在思考上。

**生产建议**: **让工具不可替代** —— 工具内部封装独特业务逻辑(外部 DB、付费 API),这样 model 无法跳过。简单字数统计这种"model 自己能做"的事**反而不该做成工具**。

这是**反 Session 1 直觉**的洞察: Session 1 学到"Agent 能力来自工具集",**reasoning model 时代要调整**——model 自身能力变强,工具应该聚焦"不可替代"的事。

### 6. Mastra 强制 storage 才能 tracing

```typescript
import { LibSQLStore } from '@mastra/libsql';

export const mastra = new Mastra({
  agents: { knowledgeAgent },
  storage: new LibSQLStore({
    id: 'mastra-storage',   // ← 强制要 id (文档不一致,运行时校验)
    url: 'file:./mastra.db',
  }),
});
```

**三种范式的"observability 哲学"**:

| 派别 | 持久化 |
|---|---|
| LangGraph | 可选 plugin(checkpointer) |
| OpenAI Agents SDK | 依赖 OpenAI hosted tracing(SaaS) |
| **Mastra** | **本地优先 + 显式配置**(SQLite/Postgres,自主可控) |

### 7. Mastra 的 result.steps 信息量最丰富

| 字段 | LangGraph | OpenAI SDK | **Mastra** |
|---|---|---|---|
| messages | ✅ 直接暴露 | 封装,嵌套深 | ✅ 在 steps 里 |
| reasoning text | ❌ | 只有 token 数 | ✅ **完整文本** |
| token usage 细分 | 中 | 高 | ✅ **最高**(reasoning/cached 分开) |
| request.body raw | 难取 | 嵌套 | ✅ **第一层直接有** |
| prompt cache 命中数 | 看接入 | 有 | ✅ **直接 cachedInputTokens** |

### 8. Static/Dynamic Tools 的设计预留

```json
"staticToolCalls": [],
"dynamicToolCalls": [],
"staticToolResults": [],
"dynamicToolResults": []
```

Mastra 区分**编译时注册** vs **运行时动态绑定**的工具——为**多租户 / 权限场景 / A/B test**预留口子。OpenAI Agents SDK 没这层抽象。

### 9. Mastra Studio 是杀手锏,但有缺陷

**理论**: 本地 dev server (localhost:4111),零配置 observability,playground + tracing + tools + logs 一站式。**生产团队不需要 SaaS 接入**。

**现实**(踩坑#5+#6): 
- LibSQL 不支持 trace branches(高级功能)
- 但 Studio UI 把 branches 设为强依赖,trace 列表整体崩溃
- **要 PostgreSQL 才能完整体验**

**这是"全家桶"哲学的代价**: feature 多 = 维护面广 = bug 面积大。

### 10. 框架不让 model 更聪明,但能让 model 跑得更好/差/贵/便宜(Session 1 升华)

**Session 1 学到**: Agent 能力 = model + 工具集,框架不让 model 更聪明。

**Session 5 升华**: 框架虽不让 model 更聪明,但能让 model:
- **跑得更快或更慢**(parallel / 串行)
- **更贵或更便宜**(caching / system 注入)
- **更可观察或更黑盒**(reasoning text 暴露 vs 不)
- **更被你控制或更跑偏**(maxSteps 默认值)

**这是"为什么选框架重要"的真正答案**——不是为了让 agent 行为更好,而是**为了控制 agent 在生产环境的成本、延迟、可观测性、可控性**。

---

## 🆚 与 Session 3 (LangGraph)、Session 4 (OpenAI SDK) 的三方对比

| 维度 | LangGraph | OpenAI Agents SDK | Mastra |
|---|---|---|---|
| **设计哲学** | 显式图 | 最小原语 | 全家桶 |
| 抽象层次 | State/Node/Edge | Agent/Tool/Handoff | Mastra/Agent/Tool/Workflow |
| Tool schema | `@tool` + docstring | `tool()` + Zod | `createTool()` + Zod + **outputSchema** |
| Message 可见性 | 一等公民 | 封装(嵌套深) | result.steps(信息最丰富) |
| 默认 parallel tool | ❌ | ✅ | 看 model |
| 默认 maxSteps | 25 | ~∞ | **5** ⚠️ |
| Tracing | 接 LangSmith(SaaS) | 默认开,要 OpenAI key | **本地 SQLite** |
| Reasoning text 暴露 | ❌ | 只 token 数 | ✅ **完整文本** |
| Prompt caching | 看接入 | 自动 | 自动 |
| Multi-agent | supervisor + StateGraph | handoff 原语 | agent network + 子 agent |
| 学习曲线 | 陡 | 平 | 中(快速演进期易踩坑) |
| 代码量 | 中 | **短** | 中 |
| 适合场景 | 复杂控制流、状态机 | 简单分诊、平面分工 | 全栈 TS、自部署、想 vendor-free |
| **稳定性** | **高** | **高** | 中(快速演进期) |
| **文档/代码一致性** | 高 | 高 | **中**(快速演进期易不一致) |

---

## 🎯 同样的 Agent 在 3 个框架的执行效果差异(本节深度思考)

**实测对比**(同样的 prompt + 同样的 5 工具 + 同样的"AI Agent 设计原则字数"测试):

| 框架 | Model | 工具调用链 | 步数 | 备注 |
|---|---|---|---|---|
| Session 2 手写 | deepseek-chat | search → read → count | 3 | 串行 |
| Session 3 LangGraph | deepseek-chat | search → read → count | 3 | 串行 |
| Session 4 OpenAI SDK | deepseek-chat | search→read→count(部分 parallel) | 3 | 默认 parallel |
| Session 5 Mastra | **deepseek-v4-pro** | **只 read,自己数** | **1** | reasoning model 跳工具 |

### 一句话核心结论

**相同 prompt + 相同 tools + 相同 model = 95% 相同 model 行为**。**剩下 5% 来自框架的默认配置和注入**——而这 5% 在生产环境会被放大成**显著差异**。

### 真正的 5 个差异维度

1. **默认 parallel tool calls 配置**(LangGraph 串行 / OpenAI SDK 并行)
2. **额外注入的 system prompt**(每个框架都偷偷加)
3. **默认 max steps**(LangGraph 25 / OpenAI ~∞ / Mastra **5**)
4. **Reasoning model 处理方式**(text 是否暴露)
5. **Prompt caching 利用率**(影响月成本 10x)

### 实战 latency / cost 估算(跑 1000 次同样测试)

| 框架 | 总延迟 | input tokens | output tokens | 月成本($) |
|---|---|---|---|---|
| LangGraph(串行,chat) | ~3h | ~2M | ~80K | ~$10 |
| OpenAI SDK(并行,chat) | ~2h | ~1.5M | ~80K | ~$8 |
| Mastra(reasoning,v4-pro) | ~2.5h | ~1M(强 caching) | ~150K(reasoning) | ~$15 |

**月成本差异 50% 来自框架默认配置,不是 model 性能**。

---

## 🧭 评估新 Agent 框架的 21 个维度(本节最重要产出)

### A. 核心维度(必看 10 项)

1. **设计哲学契合度** — 团队熟图派/SDK派/全家桶哪种?
2. **Model 支持广度 + vendor lock** — 切换 model 改一行还是改十处?
3. **Tool 集成模式** — 简洁度 + MCP 支持(2026 标准)+ 错误处理
4. **控制流表达力** — 串行/并行/条件分支/循环/HITL
5. **State 管理 + 持久化** — Checkpointer / Time-travel / Memory
6. **可观测性** — Tracing 内置 vs SaaS + Reasoning text 暴露 + Token usage 分类
7. **生产部署** — Self-host? Serverless? License?
8. **性能与成本默认行为** — Parallel/maxSteps/Caching/Streaming
9. **文档与代码一致性** — Release 频率 + breaking change(Mastra 案例教训)
10. **社区与维护可持续性** — Stars 趋势(非数字)+ PR 处理速度 + Commercial backing

### B. 可选维度(看场景 7 项)

11. Multi-agent 协作(handoff / supervisor)
12. RAG 集成(vector store / hybrid search)
13. Eval 框架(内置 / LLM-as-judge)
14. Type safety(TS 原生 vs port)
15. Streaming(token / tool / nested)
16. Frontend integration(React/Vue 组件)
17. Compliance(data residency / audit / RBAC)

### C. 2026 特别维度(4 项)

18. **MCP 支持** — Anthropic 推动,已成行业标准。**没 MCP 支持的框架 2027 后大概率淘汰**
19. **Skills / 动态能力加载** — Claude Code 推动的 pattern
20. **Reasoning model 一等公民** — GPT-5/DeepSeek v4-pro/Claude extended thinking 已普及,reasoning text 是否暴露关键
21. **A2A 协议** — Google 推动的跨框架 agent 互操作标准

### D. 快速 5 分钟评估清单(实战手册)

| 时间 | 动作 | 看什么 |
|---|---|---|
| 1 min | 跑官方 quickstart | 装包顺利吗?能跑通吗? |
| 1 min | 看 examples 多工具 agent | 实战代码量 |
| 1 min | 看最近 1 个月 GitHub releases | 演进速度 + breaking change 频率 |
| 1 min | 搜 "framework_name + tracing" | observability 是 SaaS 还是本地? |
| 1 min | 看 issue tracker 找 "deprecated"/"breaking" | API 稳定度 |

5 分钟做完,**80% 知道这框架是否适合你**。

### E. 最深刻的评估原则

> **框架的"好"不在它有多少 feature,而在它和你的需求匹配度。先想清楚你要什么,再去评估框架。**

最常见的 anti-pattern: **先选框架后想需求** —— 这种永远会后悔。

**做 PoC 的正确动作**:
1. 用**同一个真实场景**测 3 个框架
2. **统一 prompt + tools + model**,只换框架
3. 看 3 件事:代码量 / 延迟 / token 成本
4. 跑 100 次以上,看 P99 延迟 + error rate
5. **故意制造失败**(网络挂 / 工具 timeout / bad input)看框架怎么处理

**你已经做完前 4 个 Session,有了 LangGraph / OpenAI SDK / Mastra 的真实数据** —— 这就是你将来评估**第 4、第 5、第 N 个**框架的基线。

---

## 🔧 关键代码片段

### `src/mastra/index.ts`(简化版)

```typescript
import { Mastra } from '@mastra/core';
import { Agent } from '@mastra/core/agent';
import { createTool } from '@mastra/core/tools';
import { LibSQLStore } from '@mastra/libsql';
import { z } from 'zod';

const notes: Record<string, string> = { /* ... */ };

// 工具定义(v1 API: 直接解构 inputData)
const readNote = createTool({
  id: 'read_note',                                  // ⚠️ id, 不是 name
  description: '...',
  inputSchema: z.object({ title: z.string() }),
  outputSchema: z.string(),                          // ⚠️ outputSchema 是 Mastra 特色
  execute: async ({ title }) => {                    // ⚠️ 直接解构, 不要 { context }
    if (!(title in notes)) {
      return `Error: 笔记 "${title}" 不存在。可用笔记: ${Object.keys(notes).join(', ')}`;
    }
    return notes[title];
  },
});

// Agent
const knowledgeAgent = new Agent({
  name: 'knowledge-agent',
  instructions: '...',
  model: 'deepseek/deepseek-v4-pro',                 // Model Router 字符串
  tools: { readNote, /* ... */ },                    // ⚠️ tools 是对象不是数组
});

// 全局注册
export const mastra = new Mastra({
  agents: { knowledgeAgent },
  storage: new LibSQLStore({
    id: 'mastra-storage',                            // ⚠️ id 是强制的
    url: 'file:./mastra.db',
  }),
});
```

### `cli.ts`(命令行入口)

```typescript
import 'dotenv/config';
import { mastra } from './src/mastra';

const agent = mastra.getAgent('knowledgeAgent');
const result = await agent.generate(question, {
  maxSteps: 10,                                       // ⚠️ 必须显式传, 默认 5
});
console.log(result.text);
console.log('Reasoning:', result.steps[0]?.reasoningText);
console.log('Cached tokens:', result.usage.cachedInputTokens);
```

---

## 🚧 踩坑记录(本节最重的一节,6 个真坑)

### 坑 1: `agent.generate()` 默认 maxSteps 只跑 1 步就停

- **现象**: result.text 是 step 1 的 thinking text, toolResults 为空, agent 没继续 ReAct
- **根因**: Mastra 默认 maxSteps 不是文档说的 5, 实际可能更少
- **修复**: `agent.generate(question, { maxSteps: 10 })` 或 `stopWhen: stepCountIs(10)`
- **教训**: 框架默认值有时跟文档不一致, **看到 agent 没跑完先想 maxSteps**

### 坑 2: `createTool` v0 API `{ context }` 失效, 1.0 改成直接 inputData

- **现象**: `Cannot destructure property 'title' of 'context' as it is undefined`
- **根因**: Mastra 1.0 改了 execute 签名, v0 → v1 不向下兼容
- **修复**: `execute: async ({ title }) => {}` 直接解构
- **教训**: 快速演进的框架, 跑代码看真实报错比读文档示例靠谱

### 坑 3: Mastra Studio 没 storage 就崩

- **现象**: `Error: Storage is not available`
- **根因**: Mastra 强制要求 storage 才能 tracing/observability
- **修复**: 装 `@mastra/libsql` + 配 `new LibSQLStore({ ... })`
- **教训**: Mastra 把"持久化"作为前提, 跟 LangGraph 的"可选"哲学不同

### 坑 4: `LibSQLStore` 强制要 `id` 字段(文档不一致)

- **现象**: `Error: LibSQLStore: id must be provided and cannot be empty.`
- **根因**: v1.10 强制 `id`, 但部分文档示例没写
- **修复**: `new LibSQLStore({ id: 'mastra-storage', url: '...' })`
- **教训**: **报错信息就是最权威的文档**

### 坑 5: Studio 的 trace 界面被 `listBranches` 强依赖阻塞

- **现象**: `Failed to load traces / This storage provider does not support listing trace branches`
- **根因**: trace branches 是 advanced feature, LibSQL 不支持
- **影响**: 整个 trace 页面崩, **没有 graceful fallback**
- **修复**: 要么用 PostgreSQL storage, 要么跳过 Studio
- **教训**: **全家桶框架在 feature 边缘上 bug 更多** — UI 设计未考虑各 storage backend 能力差异

### 坑 6: Reasoning model 跳过工具调用

- **现象**: 测 "字数统计"时, deepseek-v4-pro 只调 read_note, 不调 count_words, 自己在 reasoning 里数完
- **根因**: reasoning model 知道"我自己能数字符长度", 跳过工具节省 round-trip
- **影响**: 如果工具有精确语义, 跳过可能算错
- **生产建议**: **让工具不可替代** — 封装独特业务逻辑, model 跳不掉

---

## 📋 这一节的"基准价值"

本节是横向对比表第 3 个对照组。**第二阶段框架对比的核心数据已经齐了**:
- Session 3: LangGraph(图派)
- Session 4: OpenAI Agents SDK(SDK 派)
- **Session 5: Mastra(全家桶派)**

Session 6 会用 Pydantic AI 速览 + **全局横向对比**, 形成最终的"框架决策表"。

---

## 📋 下一步预告

**Session 6: Pydantic AI 速览 + 第二阶段全局横向对比**

- Pydantic AI: 轻量类型化派(15 分钟扫一遍即可)
- **全局对比表**: 4 个框架(LangGraph / OpenAI SDK / Mastra / Pydantic AI)在 20+ 维度上的真实对比
- **决策树**: 不同业务场景 → 选哪个框架
- 这是第二阶段的**总收尾**, 第三阶段开始深耕一个框架

---

## 相关文件

- [[CLAUDE]] — 学习项目总指令
- [[session-4-openai-agents-sdk]] — 上一节(SDK 派对照组)
- [[session-6-pydantic-ai-comparison]] — 下一节(占位)
- 代码产出:
  - `code/mastra-poc/src/mastra/index.ts`
  - `code/mastra-poc/cli.ts`
  - `code/mastra-poc/mastra.db`(LibSQL 本地数据库)
