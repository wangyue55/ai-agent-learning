---
date: 2026-06-04
type: retrospective
tags: [Agent, AI, HarnessEngineering, ContextEngineering, PromptEngineering, Capstone, PhaseOne, LangGraph, DeepSeek]
project: ai-agent-learning
status: active
---

# Session 26 · C6-3 · Harness Engineering 系统化 + 阶段一（C1–C6）收口

C6 第三块，纯整合、不补探针。把第三阶段（S7–11 production 基础设施）+ C1–C5 + 刚做的 C6-1/C6-2 全部归位到一张 Harness 地图，回扣三条认知主线，压轴收阶段一。

**结论先行**：Harness Engineering 不是与 Context/Prompt 并列的第三块，而是**母体**——Model + Harness = Agent，Harness ≈ 除模型外的一切（S12: ~98.4%），Context 与 Prompt 是它内部的两道工序。C6-3 = 把 C6-1/C6-2 系统化的两道工序**装回母体**，连同其余 harness 子系统排成一张"管理智能的 N 个面"的全景图。三大 Engineering 作为简历命名技能并列，作为机制则 **Harness ⊃ {Context, Prompt} + 其余**。阶段一（C1–C6 公共内核）至此收口。

## 本节目标

1. **正名**：讲清 Harness Engineering 是什么、与 Context/Prompt 的嵌套关系。
2. **全景地图**：把 S7–11 + C1–C5 + C6-1/C6-2 归位成一张 harness 图（含 mermaid）。
3. **回扣三认知主线**：框架 vs LLM 进化 4 次 / agent=管理智能 / production 80% 在基础设施。
4. **衔接开源作品**（阶段二接口，不在 C6 做）。

## 一、正名：Harness Engineering 是什么

Model + Harness = Agent。模型是智能，harness 是把智能变成可用 agent 的**其余一切**。S12 把它钉死：Claude Code **~98.4% 是基础设施**，只有极小一块面向模型的 prompt。所以 **Harness ≈ 那 98.4%**。

关键关系：**Harness 是最大的圈，Context Engineering（C6-1）和 Prompt Engineering（C6-2）是它内部的两道工序。** C6-3 把它们装回母体，连同其余子系统排成全景。三大 Engineering 不是平级三块——命名技能并列，机制上嵌套。

## 二、Harness 全景地图：管理智能的 N 个面

组织原则 = S14"agent = 管理智能的工程"——每个 harness 子系统在管理智能的某一个面：

```mermaid
flowchart TB
    subgraph H["Harness ≈ 除模型外的一切（S12: ~98.4%）"]
        subgraph CORE["不变内核（S1）"]
            M["Model 智能<br/>DeepSeek"] --- L["Agent Loop<br/>model+tools+循环<br/>agent_graph"]
        end
        CTX["看到什么 → Context 层（C6-1）<br/>什么进/何时进/进多少/布局 四轴"]
        PRM["怎么对话 → Prompt 层（C6-2）<br/>人设/规则/约定/措辞"]
        TOOL["怎么作用世界 → Tool 层<br/>定义/执行/MCP（C2）"]
        ORCH["控制流/分工 → 编排层<br/>plan-execute（C4-1）/ 多 agent（C5）"]
        MEM["状态怎么存 → 记忆/持久化<br/>checkpoint（S8）"]
        STR["产出怎么流出 → 流式（S7）"]
        HIT["人怎么介入 → HITL（S9）"]
        DEP["怎么上线 → 部署（S11）"]
        EVAL["好不好 → 可观测 + Eval（S10/11 + C1）<br/>★ 元能力/标尺,衡量上面所有"]
    end
    CORE --- CTX & PRM & TOOL & ORCH
    CORE --- MEM & STR & HIT & DEP
    EVAL -. 衡量 .-> CORE
    EVAL -. 衡量 .-> CTX
    EVAL -. 衡量 .-> ORCH
```

读图三点：(1) **不变内核**只有 model + loop（S1 就懂的那点），小得很；(2) 围着它全是 harness 子系统，**production 80% 工作量都在这圈**（S7–11 + C1–C5）；(3) **Eval（C1）是元能力**，不在某一面里，是架在所有面之上的标尺——S14"先有标尺再加功能"。Context（C6-1）和 Prompt（C6-2）是这圈里被 C6 刚系统化的两道工序。

## 三、回扣三条认知主线

**主线 1 · 框架 vs LLM 进化 4 次**（S14）：S1"框架不让 model 更聪明" → S5"但框架控制成本/延迟/可观测/控制力" → S12"98.4% 是基础设施" → S12-思考3"LLM 是一个人的智慧，agent 是管理一个/多个人完成项目"。这条弧 = harness 从"好像不重要"走到"就是 agent 本身"。**C6 兑现了弧的终点**——把"98.4%"里 Context/Prompt 两块讲清，给"框架就是 agent"补上可量化细节。

**主线 2 · agent = 管理智能的工程**：Spring 不让 Java 更强，但让大型 Java 工程成为可能；agent 框架不让 LLM 更聪明，但让 LLM 完成复杂项目成为可能。C1–C6 全是"管理"的不同侧面——eval 管衡量、context 管喂料、prompt 管指令、multi-agent 管分工、cache 管省钱。

**主线 3 · production 80% 在基础设施**：地图那一圈就是证据，agent 逻辑（loop）很小。C6 本身**没新增基础设施**——是把已有基础设施里 Context/Prompt 两块"正名"系统化。这恰好是 C6 的定位：不造新东西，把做过的整合成可对外讲的认知。

## 四、衔接开源作品（阶段二接口，不在 C6 做）

三大 Engineering 系统化产出 = 开源项目的**理论骨架**：Context 四轴 + Prompt 原则集（含措辞杠杆∝不确定性 + 约束注入 + spec 无歧义）+ Harness 地图 = 架构文档；C1–C6 的探针代码（每个配机制讲解 + 实测数据 + 诚实标注）= 一个"**带机制讲解和实测数据的 agent harness 教学项目**"的现成内容。衔接路径：知识管理 agent（学习载体）+ 探针集 + 三框架 → §14.3 那个"打磨成开源项目"分支。**但 build 是阶段二**，C6 只到"接口收敛"为止（守抵制蔓延）。

## 五、阶段一（C1–C6）收口 capstone

阶段一公共内核全部完成。带走的不是 API，是**一套对外可讲的 agent 工程认知框架**：

- **C1 eval 闭环** —— 元能力/标尺，先有标尺再加功能。
- **C2 MCP** —— 工具层的标准化接入。
- **C3 KV Cache + Context 机制层** —— window/cache/rot；cost 信号确定、latency 信号统计，别混。
- **C4 Skills + Planning** —— 渐进披露 desc:body；plan-execute 的隔离取舍。
- **C5 多 agent / subagent** —— 真隔离、结果回流压缩、拓扑与可审计、约束决定架构。
- **C6 三大 Engineering 系统化** —— Context 四轴（含无损/有损节流二分 + 体量比律）、Prompt（措辞杠杆∝不确定性 + 三连饱和的尺度门槛律）、Harness 全景地图（本节）。

**能力定位（诚实版）**：原理懂、框架取舍能选、production 基础设施 MVP 会搭、源码能对照、**Context/Prompt/Harness 三大 Engineering 能系统化对外讲且有实测锚**。横切诚实账：多数实测落在 cost/footprint（确定信号、玩具尺度可量），质量侧与"效应在大尺度才咬"（context rot 长 context、措辞杠杆在格式/约定维）多处留 null/延伸——这是贯穿全程的"任务套缺陷"，也是 senior 教训：**别假设效应在你尺度上咬，要量**。

**下一步（阶段二）**：开源作品（把上述骨架 + 探针集落成可对外的 agent harness 教学/工具项目）+ 继续读源码。

## 相关文件

- [[CLAUDE]] — 项目档案（阶段一收口后待更新：C6 三节完成、踩坑索引补 C6-1a F5、第五阶段进度推进）
- [[session-26-c6-1-context-engineering]] — C6-1（Context 四轴）
- [[session-26-c6-2-prompt-engineering]] — C6-2（Prompt + 业界对照）
- [[session-25-isolation-probe-topology]] — C5 收口（Harness 地图的编排/隔离面来源）
- [[session-14-multi-agent-comparison]] — 前序项目收官（三认知主线的出处）
- 探针集：`probe_cache.py` `probe_cache_latency.py`（C3）· `probe_prefix_cache.py` `probe_third_layer.py` `probe_desc_retrieval.py`（C6-1）· `probe_wording.py` `probe_wording_v2.py` `probe_context_rot.py`（C6-2）
