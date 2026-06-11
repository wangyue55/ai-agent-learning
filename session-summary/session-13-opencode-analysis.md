---
date: 2026-05-25
type: reading-note
tags: [Agent, AI-learning, OpenCode, architecture, source-analysis, model-agnostic, provider-layer, constraints, stage-4]
project: ai-agent-learning
status: active
---

# Session 13: OpenCode 源码分析

> 阶段: 第四阶段(源码分析)第二节 | 时长: ~1.5h | 日期: 2026-05-25

---

## 🎯 本节目标(回顾)

第四阶段第二节。上一节拆的 Claude Code 是闭源被泄露的;本节拆 OpenCode——从一开始就开源的 coding agent。核心命题: **约束决定架构**。

- [x] 理解 OpenCode 跟 Claude Code 的本质区别(开源 / model-agnostic)
- [x] 拆解三个设计点(Provider 层 / Context 管理 / 权限)
- [x] 理解 Provider 层的五件事
- [x] 三方对照分析(Claude Code vs OpenCode vs 自己的实现)
- [x] 形成"约束决定架构"的核心认知

---

## 📍 OpenCode 是什么

- 开源、model-agnostic 的 AI coding agent,运行在终端/桌面/IDE
- 由 SST(Serverless Stack)团队打造,Go 写成,TUI 基于 Bubble Tea
- 驱动 75+ AI provider(Anthropic / OpenAI / Google / 本地 Ollama 等)
- MIT 开源,不在外部服务器存任何代码
- 16.1 万 GitHub stars,750 万月活

### 跟 Claude Code 的本质区别

| | Claude Code | OpenCode |
|---|---|---|
| 开源 | 闭源(被意外泄露) | MIT 开源 |
| model | 只能用 Anthropic 模型 | 75+ provider,model-agnostic |
| 代码隐私 | 上传 Anthropic | 不在外部服务器存代码 |

**产业背景**: 2026.01 Anthropic 封禁第三方工具访问 Claude 订阅时,OpenCode 没崩溃反而加速增长 —— 说明 model-agnostic 不只是技术选择,是**抗供应商风险**的战略选择。

---

## 💡 核心概念(6 条)

### 1. OpenCode 的模块化架构

```
┌─────────────┐  ┌─────────────┐  ┌─────────────┐
│  TUI(Go)   │  │  桌面前端   │  │  IDE 前端   │   ← 多前端
└──────┬──────┘  └──────┬──────┘  └──────┬──────┘
       └────────────────┼────────────────┘
                         ↓ HTTP
            ┌────────────────────────┐
            │  Server (Bun/JS)       │  ← 一个 server
            │  ├─ LLM Provider Layer │
            │  ├─ Tool System        │
            │  └─ Session Management │
            └────────────────────────┘
```

client-server 设计: Go 写的 TUI + Bun/JS 的 HTTP server,多前端连同一 server。

**对照 Session 11**: 我用 FastAPI 把 agent 包成 HTTP server —— OpenCode 是同思路的 production 版(一个 server 多前端连)。我 Session 11 的架构直觉是对的。

### 2. ⭐ Provider Layer 的五件事

OpenCode 跟 Claude Code 最大的架构分歧: Claude Code 绑定 Claude 不需要 provider 层;OpenCode 支持 75+ model 必须有。Provider Layer = 对上统一接口、对下吃掉每个 model 的差异,五件事:

| 职责 | 内容 |
|---|---|
| **认证与连接** | API key 传法 / endpoint 结构 / OAuth vs key / 本地端口 vs 云 HTTPS |
| **请求/响应格式转换** | OpenAI vs Anthropic vs Gemini 的 schema 完全不同,双向翻译 |
| **能力探测与降级** | streaming / tool calling / reasoning / 结构化输出 / context window / 多模态——每个 model 支持程度不同 |
| **token 计量与成本** | tokenizer 不同 / usage 字段位置不同 / 各家价格不同 |
| **错误语义统一** | rate limit / 审核拒绝 / 超长 / 超时——错误格式五花八门,翻译成统一类型 |

我 Session 3-11 用 LangChain,这五件事是 LangChain 的 `ChatXxx` 类替我做的;OpenCode 是自己实现一套。

### 3. "为单一 model 优化" 具体优化什么

Claude Code 绑定 Claude,能做 OpenCode 做不了的优化:

| 优化项 | 内容 |
|---|---|
| **Prompt 优化** | system prompt 为特定 model 反复调最优(Claude 对 XML 标签敏感等),OpenCode 只能取 75+ model 的最大公约数 |
| **工具描述优化** | 强 model 简洁描述够用,弱 model 要啰嗦+例子;Claude Code 按 Claude 精写,OpenCode 没法两全 |
| **Reasoning 调用优化** | reasoning effort / thinking budget 按任务精调省 token;OpenCode 面对 75+ model 只能给粗略默认值 |
| **Context/compaction 优化** | 4 层 compaction 阈值依赖"知道 Claude 的 context window 多大",绑定单 model 才能精调 |

### 4. "78% 慢" 的来源

OpenCode 比 Claude Code 在相同任务上慢约 78%(Builder.io 测试)。来源:
- Provider 层翻译开销(每次请求/响应格式转换)
- prompt 取最大公约数(不能精调,可能更冗长)
- 工具描述偏保守(照顾弱 model,描述更长 = 更多 token)
- reasoning 无法精调(不能按任务省 reasoning token)
- compaction 朴素

**这 78% 不是"做得差",是 model-agnostic 架构选择的必然代价**。换来的是抗供应商风险。

### 5. 三个设计点的对照

| 设计点 | Claude Code(绑定单 model) | OpenCode(model-agnostic) |
|---|---|---|
| Provider 层 | 不需要(直连 Claude) | 必须有——吃 5 类差异 |
| Context 压缩 | 4 层精细 compaction | 朴素——没法为单 model 精调 |
| 权限 | 5 层(含 AI classifier) | 配置式 per-agent 白名单 |

权限差异的根因: Claude Code 的 Classifier 层可假设"底层是 Claude,分类够准";OpenCode 面对 75+ model(含弱本地模型),不敢赌 classifier 靠谱,所以更依赖确定性的配置式权限。

### 6. ⭐⭐ 核心认知: 约束决定架构

> Claude Code 绑死 Claude;OpenCode 要支持 75+ model。**这一个约束的差异,决定了几乎所有架构分歧。**

> **架构没有"最好",只有"最适合给定约束"。** 同样的设计问题(工具/权限/上下文),约束不同 → 答案不同。Claude Code 和 OpenCode 都是"对的",因为它们在回答不同约束下的同一个问题。

升级了 Session 6 的结论"框架选型 = 匹配需求": **架构设计 = 匹配约束,不是抄最强的那个**。

---

## 🔍 三方对照分析: Claude Code vs OpenCode vs 自己的实现

### Part A: 三方对照表(落到具体事实)

⚠️ **方法论提醒**: 对照分析要落到"项目的具体事实",不能停在"根据场景来定"这种正确的废话。下表是落地版:

| 维度 | Claude Code | OpenCode | 我的实现(具体事实) | 塑造它的具体约束 |
|---|---|---|---|---|
| Model 绑定 | 绑定 Claude | 75+ model-agnostic | DeepSeek only,全程单 model | 学习项目,DeepSeek 便宜+OpenAI 兼容 |
| Provider 抽象 | 不需要 | 必须有(5 类差异) | 没自己做,用 LangChain 的 ChatDeepSeek | 单 model 不需要;LangChain 已封装 |
| 上下文管理 | 4 层 cost-aware compaction | 朴素 | 基本没做 compaction,对话直接进 context | 学习目的+Demo 规模小,撞不到上限 |
| 权限系统 | 5 层级联(含 AI classifier) | 配置式 per-agent | Session 9 做了 2 层 HITL,用 mock | 学习目的,理解机制即可 |
| 部署架构 | hosted service | client-server 多前端 | Session 11 单 FastAPI server | 学习 production 模式,单机够用 |
| 性能 vs 灵活性 | 快但绑定 | 慢 78% 但抗风险 | 两端都没优化 | 学习不追求性能,也不需多 model |

### Part B: 三个思考题 + 深化

**思考题 1: 你的项目站在哪一端**

误解纠正: **用 LangGraph ≠ model-agnostic**。LangGraph 通过 ChatXxx 给了 model-agnostic 的**能力**,但我从没**使用**这个能力——13 个 session 全程 DeepSeek only。

> model-agnostic 是看"实际支持几个 model",不是看"用什么框架"。

正确答案: 我的项目**自始至终站在 Claude Code 那一端(单 model 绑定)**。早期手写 API、后期用 LangChain,变的只是"provider 层谁来做"。LangChain 的 provider 抽象对我是"免费搭送、但没用上"——像买了 7 座车一直一个人开。这就是为什么 13 个 session 没遇到 OpenCode 的难题——不是 LangGraph 挡了,是根本没踏进 model-agnostic 领域。

**思考题 2: agent-native model 的新问题(我答得好的一题)**

我的观察: 现在很多模型是 agent-native 的(可直接调工具),本地工具和模型原生工具调用可能冲突;model 的 reason 方式也影响 agent 框架表现。

Claude 深化——问题本质: 模型越来越 agent-native(自带 web search / code execution / 规划),agent 框架又注入自己的工具,出现重叠/冲突:
- 模型自带 code execution,框架也给 shell 工具——用哪个?
- 模型原生 web search vs 框架 search 工具——结果不一致怎么办?
- 模型自己会规划,框架也有 planning 层——打架

这让 model-agnostic 更难: 框架要判断"这个 model 自带什么、我该注入什么、怎么不冲突"——Provider 层的"能力探测"在 agent-native 时代要升级成"**能力协商**"。这是 2026 agent 工程的真实前沿问题,无标准答案。

**思考题 3: 约束决定架构用到自己身上**

我这个学习项目的约束如何塑造了 13 个 session 的选择:

| 约束 | 塑造了什么 |
|---|---|
| DeepSeek only | Session 7 必须换 ChatDeepSeek;Session 6 撞到 DeepSeek 推理模型 tool_choice 兼容性 |
| 学习目的(非 production) | Session 9 用 mock 工具;Session 8/11 是 production MVP 而非完整 production |
| 每节 1 小时 | 每节聚焦单一主题、Demo 规模小 |

换约束会怎样: 假设约束是"production 上线 + 支持 3 个 model"——Session 7 不能"换个 ChatDeepSeek 了事",得自己设计 provider 层;Session 9 的 mock 得换成真实危险操作 + 5 层权限。同样的学习路径,换组约束,每步技术选择都不同。

我的真实工作连接: B 端金融场景,要考虑存量系统对接、公司架构适配、金融领域适配。

**关于"模型在不同领域是否有差异"**: 有。差异来自训练数据覆盖、领域术语、合规对齐。金融领域三个要点: 数值推理准确性(算错代价高)、合规与可审计(每个决策要能追溯——Session 10 的 observability 派上用场)、幻觉代价更高。选型时该用自己的金融任务集实测(呼应 Session 10"行为要看统计")。

---

## 🎯 Session 13 核心收获(6 条)

1. **OpenCode vs Claude Code 的根本差异 = 一个约束** —— 绑定单 model vs 支持 75+ model
2. **Provider 层五件事** —— 认证 / 格式翻译 / 能力探测 / 计量 / 错误统一
3. **抽象有成本** —— model-agnostic 换灵活性+抗供应商风险,代价是慢 78%+无法为单 model 精调
4. **约束决定架构** —— 架构没有"最好",只有"最适合给定约束"
5. **我的项目真实坐标** —— 全程单 model(Claude Code 端),LangChain 的 provider 抽象"搭送未用"
6. **agent-native model 的新问题** —— 模型原生工具 vs 框架工具的协调(前沿,无标准答案)

---

## 🧭 方法论收获: 对照分析要落到具体

本节一个元认知教训: 做对照分析时,"根据场景/需求来定"是正确的废话。真正的对照分析要落到**项目的具体事实**——具体地说出"我的实现是什么、塑造它的具体约束是什么、我处在光谱哪个坐标"。**敢于具体地定位自己,比知道"约束决定架构"这个道理更重要**。

---

## 📋 下一步预告

**Session 14: OpenClaw + Hermes Agent 对比(第四阶段 & 全项目收官)**

- 从 coding agent 转向**多 agent 架构**
- OpenClaw: 多渠道个人助理网关(VILA-Lab 论文里 Claude Code 的对比对象)
- 多 agent 的核心问题: 协同、上下文隔离、任务委派
- 呼应 Session 12 思考题 3 的"管理一个/多个人"——"多个人"就是 multi-agent
- **全项目收官**: 14 个 session 的完整认知回顾

---

## 相关文件

- [[CLAUDE]] — 学习项目总指令
- [[session-12-claude-code-analysis]] — 上一节(Claude Code 架构)
- [[session-14-multi-agent-comparison]] — 下一节(占位,收官)
- 参考资料:
  - OpenCode 官方(opencode.ai / GitHub)
  - 社区架构分析与评测(2026)
