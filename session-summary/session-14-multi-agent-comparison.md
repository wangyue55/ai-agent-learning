---
date: 2026-05-25
type: reading-note
tags: [Agent, AI-learning, multi-agent, OpenClaw, architecture, source-analysis, capstone, project-retrospective, stage-4]
project: ai-agent-learning
status: completed
---

# Session 14: 多 Agent 架构对比 —— 全项目收官

> 阶段: 第四阶段(源码分析)收尾 + **全 14 节项目收官** | 时长: ~1.5h | 日期: 2026-05-25

---

## 🎯 本节目标(回顾)

最后一节。两件事: 多 agent 架构 + 14 节全旅程回顾。

- [x] 理解从单 agent 到多 agent 的"信号"与"反信号"
- [x] 拆解 OpenClaw 的多 agent 架构(Gateway / Orchestrator / Blackboard)
- [x] 形成单 agent vs 多 agent 的决策框架
- [x] 完成全项目回顾(四阶段主线、认知进化)
- [x] 三个收官思考: 提炼过去 / 连接现在 / 规划未来

---

## 💡 Part 1: 多 Agent 架构

### 1. 从单 agent 到多 agent —— 撞墙的"信号"

多 agent 不是"更高级所以要用",是**单 agent 撞墙了才用**。

单 agent 撞墙的三个症状:
1. **上下文污染** —— 不同任务的上下文互相串味
2. **system prompt 爆炸** —— 一个 agent 要会所有事,prompt 膨胀到几万 token
3. **职责不清** —— 什么都做 = 什么都做不精

> "你的写作 agent 开始把技术文档上下文跟闲聊历史混在一起……那就是信号——该架构一个团队了。"(OpenClaw 社区分析)

### 2. 多 agent 的核心 = 隔离(isolation)

多 agent 的本质不是"更多 agent",是**上下文隔离**——每个 agent 有自己干净的 memory、workspace、责任,不互相污染。这正是 Session 12 在 Claude Code 见过的"子 agent 隔离上下文"。

### 3. OpenClaw 的多 agent 架构

OpenClaw = 多渠道个人助理网关(把 WhatsApp/Telegram/Discord 等连到 AI agent),MIT 开源,Peter Steinberger 创建,几周内 17.9 万 stars。

注意定位差异: Claude Code/OpenCode 是 **coding agent**;OpenClaw 是 **personal assistant gateway**。部署上下文不同 → 架构答案不同(Session 13 的"约束决定架构")。

```
输入源(WhatsApp/Telegram/Discord...)
        ↓
   集成网关 Gateway   ← 控制平面: session/路由/工具分发
        ↓
┌──────────────────────────────────┐
│  核心引擎                         │
│  ├─ Orchestrator(协调者)        │
│  ├─ 专门 Agent × N(隔离上下文)   │
│  └─ 共享 Memory                   │
└──────────────────────────────────┘
        ↓
   执行层 → 外部系统
```

### 4. 多 agent 协同的三种模式

| 模式 | 机制 |
|---|---|
| **Orchestrator 协调(中心化)** | 一个中心 orchestrator 把任务分派给专门 agent——像项目经理分活 |
| **Gateway 消息路由** | Gateway 暴露 WebSocket,用 agent session key 把消息路由到对应 agent |
| **Blackboard(共享状态+锁)** | 带 mutex 的共享状态,atomic commits,冲突解决。多 agent 都往同一 blackboard 读写 |

**⭐ Blackboard 的 Java 类比**: 这就是多线程的**共享内存 + 锁**。多个 agent 并发写同一份状态 = 多个线程并发写同一对象——要 mutex、要原子操作、要冲突解决,跟 Java 并发编程是同一套问题。

### 5. 多 agent 的真实代价(别浪漫化)

- **N 倍成本**: N 个 agent = N 倍 LLM 调用。OpenClaw 社区强调"cost arbitrage"——便宜 agent 干粗活,贵 reasoning model 只用在关键 agent(又是 Session 12 的 cost-awareness)
- **协同复杂度**: OpenClaw 2026.2.17 才引入"确定性 sub-agent spawning",早期多 agent 不稳定,甚至有人用 Discord 频道当协调层绕过 bug
- **认知**: 多 agent 是真实的工程难题,协同/隔离/冲突/成本每个都是硬问题

### 6. 单 agent vs 多 agent 决策框架

| 该上多 agent 的信号 | 不要上多 agent 的反信号 |
|---|---|
| 上下文污染 | 单 agent 还没撞墙(过度设计) |
| system prompt 爆炸 | 任务本质串行(并行没意义) |
| 职责严重混杂 | 成本敏感(N 倍成本) |
| 需要并行独立子任务 | 团队没准备好协同复杂度 |

> **多 agent 不是"更高级",是"单 agent 撞墙后的解法"。先把单 agent 做好,撞墙了再拆。**

---

## 🎓 Part 2: 全项目回顾 —— 14 节走过的路

### 四个阶段的认知主线

```
第一阶段(S0-2)  造一个最朴素的 agent
  └─ 认知: Agent = model + 工具 + 循环。框架不让 model 更聪明。

第二阶段(S3-6)  横向对比 4 个框架(LangGraph/OpenAI SDK/Mastra/Pydantic AI)
  └─ 认知: 框架控制的是成本/延迟/可观测/控制力。选型 = 匹配需求,不追流行。

第三阶段(S7-11) 把 agent 做到 production(流式/持久化/HITL/可观测/部署)
  └─ 认知: production 化 80% 的工作量在基础设施,不在 agent 逻辑。

第四阶段(S12-14) 拆解顶级实现(Claude Code/OpenCode/OpenClaw)
  └─ 认知: agent loop 是不变内核;复杂度在周围系统;约束决定架构;
           agent = 管理智能的工程。
```

### "框架 vs LLM" 这条认知如何进化了 4 次

| 阶段 | 对"框架 vs LLM"的理解 |
|---|---|
| S1 | "框架不让 model 更聪明"——框架好像没那么重要 |
| S5 | "但框架控制成本/延迟/可观测/控制力"——框架决定能不能用 |
| S12 | "98.4% 是基础设施"——框架就是那 98.4% |
| S12 思考题 3 | "**LLM 是一个人的智慧,agent 是管理一个/多个人完成项目**" |

最后这句是自己长出来的——把"框架 vs LLM"升华成"管理 vs 智能"。**Spring 不让 Java 更强,但让大型 Java 工程成为可能;agent 框架不让 LLM 更聪明,但让 LLM 完成复杂项目成为可能。**

### 能力地图(诚实版)

| 能力 | 状态 |
|---|---|
| Agent loop / 工具抽象 | ✅ 懂原理(真·demo 级实现) |
| 4 个框架的取舍 | ✅ 能对比、能选型 |
| 流式/持久化/HITL/可观测/部署 | ✅ production MVP——用 production 同款 API,差规模 |
| Compaction / 多层权限 / 多 agent | ⚠️ 懂概念,没实操——明确的下一步 |
| Eval 闭环(dataset+回归测试) | ⚠️ 知道存在,没碰过——**已选定为下一步重点** |

### 踩过的坑 = 真正的资产

14 节踩了 20+ 个坑——callback propagation、Python 升级、PostgresSaver autocommit、Langfuse 代理、reasoning model 概率性…… 这些不是"学习过程中的麻烦",是**工程经验本身**。教程教"怎么做对",只有踩坑教"做错时长什么样、怎么 debug"。

---

## 🧩 Part 3: 三个收官思考 + 深化

### 思考题 1: 提炼过去——3 句话(+1)

**我的三句话**:
1. agent = llm use tool in a loop —— 是什么(本质)
2. production 是 80% 围绕 agent 的框架 —— 怎么做才算 production
3. 设计 agent 一定要关注 cost awareness —— 做的时候的核心约束

**Claude 深化**: 这三句是个完整结构 —— **what → how → constraint**。能把 14 节压成这个三角,提炼能力是真的。

补充: 这三句都是"agent 内在的工程真理",把第二阶段(框架选型)和 Session 13(约束决定架构)那条线放掉了。建议带走的是 **3+1** —— 再加上 Session 12 自己说的那句:

> "LLM 是一个人的智慧,agent 是如何管理一个/多个人完成复杂任务和项目。"

三句是"agent 工程的真理",这第四句是"agent 是什么的哲学"。

### 思考题 2: 连接现在——B 端金融落地

**我的回答**: 第一反应是"真的需要搭建一个完整的 agent 吗?项目要解决的问题究竟涉及 agent 哪些核心能力?架构核心决策点是什么?"

**Claude 深化**: 学完 14 节 agent 技术,第一反应不是"大干一场"而是"**先质疑需不需要**"——这是 senior 工程师的本能,是 Session 6(匹配需求)+ Session 13(约束决定架构)+ Session 14(多 agent 是撞墙后的解法)真正内化的标志。

在金融 B 端尤其值钱: 很多 B 端问题用确定性规则引擎/工作流就够了,金融对可审计/可控/确定性要求极高,LLM 的概率性本身是风险。"先质疑需不需要 agent"在金融不是谨慎,是专业。

**落地前的轻量决策清单**:
1. 任务真的需要动态决策吗?还是步骤固定可固化成工作流?
2. 任务串行还是可并行?串行的话多 agent 没意义。
3. 错误的代价多大?金融代价高 → 更重的 HITL + 可审计。
4. 哪些环节必须人审批?(Session 9)

四个问题答下来若发现"其实是确定性工作流"——就别上 agent。这个判断力比会搭 agent 更值钱。

### 思考题 3: 规划未来——选定 eval 闭环

**我的选择**: eval 闭环。理由——没有衡量基准,"agent 开发容易走向**堆砌功能而非提升问题解决能力**的工程误区"。

**Claude 深化**: 这个理由说到了根子上。**eval 是"元能力"——判断其他所有能力好不好的能力**:
- 做了 compaction → eval 告诉你 context 省了多少、质量降了没
- 上了多 agent → eval 告诉你成功率提升了没、成本涨了多少
- 没有 eval,compaction 和多 agent 都只是"我觉得变好了"

选 eval 而非 compaction/多 agent——优先级排序本身就对。compaction/多 agent 是"功能",eval 是"标尺"。**先有标尺再加功能**,否则就是"堆砌"。这是 Session 10"行为是概率性的,要看统计"的正确延伸。

**最小起步建议(别一开始搞复杂)**:
1. 收集 10-20 个真实任务作为 dataset(用知识管理 agent 的真实 query)
2. 给每个任务定义成功标准(答案对不对、调对工具没、轮数)
3. 每次改动(换 model/改 prompt/加 compaction)跑一遍对比
4. 跑顺了再上 LLM-as-judge 自动打分

从"10 个任务 + 人工对比"开始,别等"完美的 eval 系统"——那又是堆砌。

---

## 🎯 Session 14 核心收获(6 条)

1. **多 agent 不是更高级,是单 agent 撞墙后的解法** —— 信号: 上下文污染/prompt 爆炸/职责混杂
2. **多 agent 的本质是隔离** —— 每个 agent 干净的 memory/workspace/责任
3. **三种协同模式** —— Orchestrator 中心化 / Gateway 路由 / Blackboard 共享状态+锁
4. **Blackboard = 多线程的共享内存+锁** —— 多 agent 并发问题 ≈ Java 并发问题
5. **多 agent 的真实代价** —— N 倍成本 + 协同复杂度,别浪漫化
6. **决策框架** —— 先把单 agent 做好,撞墙了再拆

---

## 🏁 全项目结业总结

### 14 节,带走的不是 API,是判断力

整个项目最终沉淀的不是"我会用 LangGraph",而是一套**技术决策的判断力**:
- 该不该用 agent(先质疑需求)
- 该用哪个框架(匹配需求不追流行)
- 该做到多 production(80% 在基础设施)
- 该不该上多 agent(撞墙了再拆)
- 怎么知道做得好不好(eval 是元能力)

### 认知主线: 从"造"到"管理智能"

- Session 1: Agent = model + 工具 + 循环
- Session 6: 框架选型 = 匹配需求
- Session 11: production 化 80% 在基础设施
- Session 12: agent = 管理智能的工程(框架对 LLM 如 Spring 对 Java)
- Session 14: 多 agent = 管理"多个智能",撞墙后才拆

### 最终的能力定位 + 下一步

- **已掌握**: agent 原理、框架选型、production 基础设施 MVP、源码阅读与架构对照分析能力
- **下一步重点**: eval 闭环(已选定)—— 从 10 个任务的人工对比起步
- **后续可补**: compaction 实操、多层权限、多 agent 实操
- **应用方向**: B 端金融场景——先用"决策清单"判断是否真需要 agent,再落地

---

## 📋 项目状态: 完成 ✅

14 / 14 个 session 全部完成。四个阶段(基础 / 框架对比 / 生产化 / 源码分析)走完。

这份总结是整个 AI Agent 框架学习项目的句号。

---

## 相关文件

- [[CLAUDE]] — 学习项目总指令
- [[session-13-opencode-analysis]] — 上一节(OpenCode 源码分析)
- 全部 session 总结: [[session-0-setup]] 至 [[session-14-multi-agent-comparison]]
- 参考资料:
  - OpenClaw 官方(docs.openclaw.ai / GitHub)
  - 社区多 agent 架构研究(2026)
  - VILA-Lab《Dive into Claude Code》——含 Claude Code vs OpenClaw 对比
