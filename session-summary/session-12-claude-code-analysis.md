---
date: 2026-05-25
type: reading-note
tags: [Agent, AI-learning, Claude-Code, architecture, source-analysis, compaction, permission-system, cost-awareness, stage-4]
project: ai-agent-learning
status: active
---

# Session 12: Claude Code 架构分析

> 阶段: 第四阶段(源码分析)第一节 | 时长: ~1.5h | 日期: 2026-05-25

---

## 🎯 本节目标(回顾)

第四阶段开始——从"自己造 agent"切换到"读懂顶级实现"。本节拆解 Claude Code 架构。

- [x] 理解 Claude Code 整体架构(agent loop + 周围系统)
- [x] 深拆三大系统(工具抽象 / 5 层权限 / 4 层 compaction)
- [x] 理解 cost-awareness 作为架构主线
- [x] 对照分析: Claude Code vs 自己 11 个 session 的实现
- [x] 形成"能力地图"和"agent = 管理智能"的认知闭环

---

## 📍 背景: 源码意外暴露

2026-03-31,一个 npm 打包失误暴露了 Claude Code 完整内部源码——`@anthropic-ai/claude-code` v2.1.88 的发布包里留了一个 59.8MB 的 source map 文件(`.map` 调试文件本该从生产包剥离)。社区几小时内重建了整个代码库并开始拆解。

资料来源: VILA-Lab 学术分析论文《Dive into Claude Code》(arXiv 2604.14228)+ 社区逆向分析。代码规模: ~1,900 个 TypeScript 文件,~512K 行。

---

## 💡 核心概念(6 条)

### 1. ⭐ 1.6% / 98.4% —— 颠覆性的认知校准

VILA-Lab 分析结论:

> Claude Code 整个代码库里,**只有 1.6% 是 AI 决策逻辑**。另外 **98.4% 是确定性基础设施**——权限门、上下文管理、工具路由、恢复逻辑。

> "The agent loop is a simple while-loop; the real engineering complexity lives in the systems around it."

**心智模型**: Claude Code 的 agent loop 跟 Session 1 手写的 80 行循环本质一样(ask→act→observe→repeat)。它的伟大不在 loop,在 loop **周围那一圈系统**。

### 2. Agent Loop 是不变内核

```
User Input
  ↓
BUILD REQUEST (system prompt + messages + tool definitions)
  ↓
API CALL (streaming)
  ↓
解析响应 → 有 tool_calls? → 执行工具 → 结果塞回 messages → 回到 API CALL
  ↓ 没有 tool_calls
完成
```

Session 1 → Session 12 绕了一大圈,发现顶级实现的核心循环跟第一节写的一样。**ReAct 循环是 agent 的不变内核**。

### 3. 系统一: 工具接口作为核心抽象

> "By making every capability a Tool with a uniform interface (schema, permissions, execution), the system can add new tools without changing the query loop, permission system, or UI rendering. MCP tools plug in identically."

**每个能力都是一个 Tool**,统一接口三位一体:
- **schema**(给 model 的描述 + 参数)
- **permissions**(工具的权限要求)
- **execution**(执行逻辑)

**威力**: 加新工具不用改 query loop / 权限系统 / UI——对扩展开放、对修改封闭(开闭原则)。MCP 外部工具用同一接口插入。

**Java 类比**: 像 Spring 的 HandlerAdapter——实现统一接口,DispatcherServlet 不用改就能处理新 handler。

### 4. 系统二: 5 层级联权限系统

> "The cascading permission model (rules → tool logic → mode → classifier → user) balances safety with usability."

```
操作请求
  ↓
1. Rules        预设规则(如 "git add 自动允许")
  ↓ 没命中
2. Tool Logic   工具自身判断逻辑
  ↓ 没决定
3. Mode         当前权限模式(acceptEdits / plan 等)
  ↓ 没决定
4. Classifier   AI 分类器判断危险程度
  ↓ 没决定
5. User         最后才问人
```

**设计哲学**: 安全操作自动放行,危险的才打断人。

**对照 Session 9 的 HITL**:
- Session 9 的 `route_after_llm` + `DANGEROUS_TOOLS` 清单 ≈ 第 1 层(Rules)
- Session 9 的"工具内 interrupt" ≈ 第 2 层(Tool Logic)
- Claude Code 多了 Mode 和 Classifier 两层
- **认知**: HITL 不是"全有或全无",production 级是多层级联,逐层下沉,尽量在前层自动决策,最后才惊动人

### 5. 系统三: 4 层 cost-aware compaction

context window 有限,长任务 messages 会爆。Claude Code 的解法是 4 层 compaction:

> "Compaction starts with methods that require no API calls."

**cost-aware**: 压缩 context 时优先用不花钱的方法——先丢弃旧工具输出 / 去重(免费),实在不行才让 model 总结历史(花 API)。

这是 Session 10 "input token 滚雪球" 问题的 production 解法。

### 6. ⭐ cost-awareness 是贯穿全局的架构主线

> "If there is one principle running through this architecture, it is cost-awareness."

| 子系统 | cost-aware 体现 |
|---|---|
| Compaction | 先用不花钱的压缩,再用花钱的 |
| 错误恢复 | 先试免费恢复,再试付费恢复 |
| 工具搜索 | 工具定义按需加载,不全塞进 context |
| 权限 | 前 4 层自动决策,省人工成本 |

串起整个学习项目: Session 5/6(reasoning 成本)→ Session 8(resume 跳过 LLM 省钱)→ Session 10(token 滚雪球)→ Session 12(cost-awareness 是顶级 agent 架构主线)。

---

## 🔍 对照分析: Claude Code vs 自己的 11 个 session

### Part A: 对照表

| 维度 | Claude Code | 我的实现 | 定位 |
|---|---|---|---|
| Agent Loop | 简单 while 循环 | 简单 llm→tool 循环,缺 observe | 真·demo(简化了本质) |
| 工具抽象 | Tool=schema+permission+execution 三位一体 | 声明式创建,缺统一抽象 | 真·demo |
| 权限/HITL | 5 层级联 | HITL 简单实现(2 层),用 mock | 真·demo |
| 上下文管理 | 4 层 cost-aware compaction | 对话存进 context,无 compaction | 完全空白 |
| 错误恢复 | cost-aware 先免费后付费 | 简单错误处理 + fallback | production MVP |
| 持久化 | session + checkpoint | checkpointer(PostgresSaver) | production MVP |

### ⭐ 能力地图的精确划分(Claude 深化)

"demo 级"分两种,不能一概而论:

| 类别 | 含义 | 我的实现 |
|---|---|---|
| **真·demo** | 简化了本质 | agent loop、工具抽象 |
| **production MVP** | 用 production 同款 API,只是规模小 | 持久化、部署、fallback、可观测性 |
| **完全空白** | 没碰过 | compaction、多层权限、子 agent 编排 |

**关键认知**: Session 8/11 的 `AsyncPostgresSaver` / `autocommit` / 连接池 / FastAPI lifespan / `with_fallbacks`——跟真实 production 用的是同一套东西。差的不是"质",是规模和边界处理(并发量、监控告警、多区域)。**不要妄自菲薄,也不要高估**。

---

## 🧩 Part B: 三个思考题 + 深化

### 思考题 1: 能力地图——observability 最接近 production

**我的判断**: callback + Langfuse 最接近 production,关注内容(LLM/tool 调用、token、耗时、input/output)跟 production 基本一致。

**Claude 深化**: 判断对。但 observability 的 production 下一步是 **evaluation 闭环**:
```
监控数据 → 发现问题 → 改进 → 验证改进 → 回到监控
```
- 把 trace 里的 bad case 收集成 dataset
- 用 dataset 做回归测试(改 prompt/换 model 自动验证有没有变差)
- LLM-as-judge 自动打分

这是 LangSmith/Langfuse 平台层除 trace 外的另一半(dataset + eval)。Session 10 只用了 trace,**没碰 eval**——这是 observability 能力地图的下一块空白。

### 思考题 2: ⭐ 设计一个不花钱的 compaction(最重要)

**我的设计**(3 策略):
- 策略 1: 早期 tool 调用信息不保存(只留最近 3 次),关注用户指令和 LLM 结论
- 策略 2: 早期 reasoning 思考过程不保存
- 策略 3: 超长对话只保留最近 10 次

**Claude 深化——3 个关键补充**:

**深化 1: 策略 1 有隐藏 bug——成对丢弃**

回想 Session 8 踩的坑: `AIMessage(tool_calls)` 后面必须紧跟对应的 `ToolMessage`,否则 API 报错。

如果 compaction 丢掉旧 `ToolMessage` 却留下对应的 `AIMessage(tool_calls)`——messages 序列违反 API 约束,整个请求崩。

✅ **正确做法**: 丢 tool 信息必须**成对丢**——`AIMessage` 的 tool_calls 和对应 `ToolMessage` 要么一起留要么一起丢(或整轮折叠成摘要),不能拆散。

→ Session 8 的踩坑,直接是 compaction 设计的约束条件。

**深化 2: 不能纯按"最近 N 次"截断——要保留锚点**

纯时间窗口截断会丢掉最初的任务描述、关键决策——agent 会"忘了在干什么"。

Claude Code 的做法叫 **pinning**("cache edit block pinning")——关键内容 pin 住永不压缩: 系统 prompt、最初任务描述、关键决策/里程碑。

✅ 正确结构: **头部锚点 + 尾部最近窗口 + 中间压缩**。

**深化 3: 3 个策略该排成"分层渐进",这就是 Claude Code 的 4 层**

策略不该并列,有安全性高低之分,该排成渐进的层:

| 层 | 策略 | 安全性 | 触发时机 |
|---|---|---|---|
| 1 | 丢最老的 tool 输出(成对) | 最安全 | context 60% |
| 2 | 丢旧 reasoning 思考 | 较安全 | 75% |
| 3 | 旧对话折叠成摘要(✅ 这步才花 API) | 有损 | 90% |

这就是 Claude Code 4 层 compaction 的 cost-aware 思路: 先用不花钱、最安全的,逼到极限才用花钱的。

**结论**: 这个设计已经对了 80%。缺的是: 成对丢弃(Session 8 约束)、锚点保留、分层渐进而非并列。

### 思考题 3: ⭐ "1.6%" 的启发——本项目最有高度的回答

**我的回答**:
> "agent 是一个任务管理和项目管理的工程学思考。面临复杂任务和项目,如何设计流程、知识、信息同步、agent 协同机制,能用不断演进/迭代的模式推进项目,且在过程中保证质量和方向正确,关键核心信息和决策可检测可控制,出错时能纠偏/回退。**llm 是单个人的智慧和能力,而 agent 是如何管理一个/多个人去完成复杂任务和项目。**"

**Claude 深化——把这个洞察钉深三层**:

**(1) "管理"视角解释了 1.6%**

LLM = "一个聪明的人";agent 系统的 98.4% 基础设施 = 管理这个人的工程体系(流程=agent loop / 信息同步=context 管理 / 质量门=权限 / 纠偏回退=checkpoint / 监控=observability)。

一个再聪明的人,没有管理体系也完不成大型项目。1.6% 是"那个人的聪明",98.4% 是"让这份聪明能完成真实项目的管理体系"。

**(2) 这跟 Java/Spring 背景是同一回事**

Spring 让 Java 这门语言更强了吗?没有。Java 语法、JVM 能力,Spring 一点没改。但 Spring 提供了管理大型工程项目的脚手架(DI、事务、AOP、生命周期)。

> **Agent 框架对 LLM,就是 Spring 对 Java**: 不改变"内核多强",提供"让内核能完成复杂工程的管理体系"。

**(3) 认知闭环: 从 Session 1 到 Session 12**

Session 1 学的"框架不让 model 更聪明",最终形态是——**框架不改变智能,框架管理智能**。从 Session 1 到 Session 12,这条线闭环了。

**(4) 已经摸到第四阶段后面的门**: 回答里说的"多 agent 协同机制"正是 Session 14(OpenClaw/Hermes 多 agent 对比)的主题。

---

## 🎯 Session 12 核心收获(6 条)

1. **agent loop 是不变内核** —— Session 1 写的跟 Claude Code 本质一样
2. **1.6% / 98.4%** —— agent 工程的复杂度在 loop 周围的系统
3. **三大系统** —— 工具抽象(开闭原则)/ 5 层级联权限 / 4 层 cost-aware compaction
4. **cost-awareness 是架构主线** —— 先免费后付费,贯穿 compaction / 错误恢复 / 工具加载
5. **能力地图** —— 基础设施是 production MVP,compaction/多层权限/子 agent 是空白
6. **agent = 管理智能的工程** —— 框架对 LLM 如 Spring 对 Java

---

## 📋 下一步预告

**Session 13: OpenCode 源码分析**

- 从 Claude Code(闭源、被泄露)转向 OpenCode(开源 coding agent)
- 对比: 开源实现怎么回答 Claude Code 同样的设计问题
- 重点看开源项目在"工具系统 / 权限 / 上下文"上的不同取舍
- 第四阶段还剩 Session 14(OpenClaw + Hermes 多 agent 架构对比)

---

## 相关文件

- [[CLAUDE]] — 学习项目总指令
- [[session-11-langgraph-deployment]] — 上一节(部署,第三阶段收尾)
- [[session-13-opencode-analysis]] — 下一节(占位)
- 参考资料:
  - VILA-Lab《Dive into Claude Code》arXiv 2604.14228
  - 社区逆向分析(架构 deep dive / Rust rewrite)
