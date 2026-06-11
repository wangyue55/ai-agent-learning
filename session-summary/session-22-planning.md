---
date: 2026-06-01
type: retrospective
tags: [Agent, AI, Planning, ReAct, PlanExecute, ReWOO, LangGraph, DeepSeek, Eval]
project: ai-agent-learning
status: active
---

# Session 22 · C4-1 · Planning 作为独立模块

C4 上半场。把"规划"从 ReAct 循环里拎出来做成**显式模块**(planner / executor / replan 三节点),踩着 C1 的同一份 `eval/dataset.yaml`,跟纯 ReAct 的 `agent_graph.py` 跑同一批任务做对照,量"显式 plan 到底买到/付出了什么"。

**结论先行**:在这套 5 笔记玩具任务上,planning 的**质量价值恒为零**(0 个 verdict 翻转),只有**成本随复杂度上升**(+3 固定信封 → 重任务 +6 → 不可能任务 +5)。不是 planning 没用,是这套尺缺少"让贪心 ReAct 撞墙"的样本,测不到它的用处——C3 latency"未显形"纪律的直接复用。

## 本节目标

1. 把 Planning 作为独立模块理解:它与 ReAct 隐式规划的区分轴是什么。
2. 在 LangGraph 上搭一个最小 Plan-and-Execute 探针,看见三个机制点:显式 plan 产物 / plan-execute 解耦 / replan 循环。
3. 用 C1 的尺做数据回扣:plan-execute vs ReAct 跑同一 dataset,对比 step / trajectory / verdict。
4. 拔高:把 ReAct、Plan-Execute 以及其他 agent 设计模式归位,理清各自适合的任务。

## 核心机制(讲解)

**区分轴只有一条:规划相对执行发生在何时、是不是显式产物。**

- **ReAct**:规划与执行**交织**,每步临场决定下一动作,计划隐式、易逝、贪心(只看下一步)。`agent_graph.py` 全程没有"计划"这个东西——`should_continue` 只看最后一条消息有没有 tool_calls。
- **Plan-and-Execute**:规划**前置**成显式产物(`plan: list[str]`),planner / executor 解耦,执行中可 replan。

三个机制点对应三个节点:
1. **显式 plan 产物**:`State.plan` 是一等公民数据结构,可检视、可持久、可给人审批。
2. **plan/execute 解耦**:planner 产计划、executor 消费。
3. **replan 循环**:每步后判断 END 或重算剩余计划。

旁证两个(只讲不实现):**ReWOO**——一次性规划全部步骤(带 `#E1` 占位变量),执行时不再回头调 planner,省 token(接 C3 成本线);**Todo-list**——Claude Code 在 ReAct 主循环上挂一个显式 todo 做引导,是"隐式→显式"的现实桥梁。

Java 类比:ReAct ≈ 事件循环里每轮 `if/else` 派发下一调用、走一步看一步的解释器;Plan-Execute ≈ 先让 query planner 产出 execution plan、再迭代执行的预编译器;replan = 执行中按中间结果改写剩余 plan。

## 关键设计决策

1. **执行器复用 `agent_graph.app`(sub-ReAct)**:每个 plan step 直接 invoke 一整个 ReAct 图。两层嵌套——外层 plan/execute/replan,内层每步一个完整 ReAct 循环。这个决策本身埋下了本节最大的发现(见坑 16/17)。
2. **复用 run_eval 的 `AGENT_MODULE` 切换 + 同一份增补 dataset**:`AGENT_MODULE=agent_plan_execute uv run python run_eval.py` 自动输出带 `-plan_execute` tag 的 baseline,runner 零改动(C2 的机制直接复用)。新增 T6-01/T6-02 加进**同一个** dataset,两版跑同一把尺(单一变量),对照前先用新 dataset 重跑 ReAct baseline。
3. **规划 LLM 调用的 usage 拷到一条无 tool_calls 的纯 AIMessage**(`_accounting_msg`):step_count / token 成本如实反映规划开销,但 trajectory 不被 schema 工具(Plan/Act)污染,保持与 ReAct 可比。
4. **不用 Union 结构化输出**:replan 用 flat 的 `finished / response / plan` 三字段判别,绕开 DeepSeek 对 anyOf 不友好(呼应坑 7"OpenAI 兼容≠一致")。

## 关键代码

`agent_plan_execute.py` 的执行器节点——每步钻进一个完整 ReAct:

```python
from agent_graph import app as react_executor   # ← 执行器就是项目里的 ReAct

async def execute_step(state: PlanExecute) -> dict:
    current = state["plan"][0]
    done = [s for s, _ in state["past_steps"]]            # ← 只传步骤描述,不传上一步结果(坑 17 根源)
    task_msg = f"总目标:{state['input']}\n已完成:{done}\n现在只执行这一步:{current}"
    sub = await react_executor.ainvoke({"messages": [HumanMessage(content=task_msg)]},
                                       {"recursion_limit": 25})
    result = sub["messages"][-1].content
    merged = [m for m in sub["messages"] if not isinstance(m, HumanMessage)]
    return {"past_steps": [(current, result)], "messages": merged}
```

记账消息(成本计入、轨迹不污染):

```python
def _accounting_msg(raw, text):
    return AIMessage(content=text, usage_metadata=getattr(raw, "usage_metadata", None))
```

dataset 增补:T6-01(heavy 顺序档,字数最多,陪 T3-01)、T6-02(条件分支档,逼 replan),均 auto 判分。

## 结果(Findings)

step 差 = AIMessage 数差 = 模型调用次数差(成本代理量)。方向:plan_execute − ReAct。

```
 task   | plan-exec | ReAct | Δsteps | 备注
 T1-01  |     5     |   2   |  +3    | 固定信封
 T1-02  |     5     |   2   |  +3
 T1-03  |     6     |   3   |  +3
 T2-01  |   7,7,7   | 4,4,4 |  +3    | repeat×3,稳定
 T2-02  |     7     |   4   |  +3
 T2-03  |     7     |   4   |  +3
 T3-01  |    10     |   4   |  +6    | ★重任务反更糟,list_notes×2
 T3-02  |     7     |   4   |  +3
 T3-03  |     7     |   4   |  +3    | manual_review
 T4-01  |     5     |   3   |  +2
 T4-02  |     8     |   3   |  +5    | ★不可能任务空转
 T4-03  |     5     |   2   |  +3
 T5-01  |     6     |   2   |  +4
 T5-02  |     4     |   1   |  +3    | 都跳工具,都 fail(planning 没救回工具纪律)
 T6-01  |    10     |   4   |  +6    | ★T3-01 的独立佐证
 T6-02  |     7     |   4   |  +3    | 分支任务,replan 未承重
```

### Finding 1(头条)· 0 verdict 翻转

换上 plan-execute,16 个任务(含 3×repeat)**无一改变 pass/fail**。质量层面,显式规划买到了零。compare 工具把这条当"理想噪声地板"一笔带过,其实它在跨 agent 对照里才是真信号。(注:该 compare 工具是为 C1 同 agent 重跑的回归设计,它把 16 个"行为漂移"标成"模型非确定性"是**误标**——这里是两个不同 agent,那 16 个是结构性差异,不是噪声。)

### Finding 2 · +3 调用的固定信封

T1/T2/T3-02/T3-03/T4-03/T5-02 全是 +3 = `planner(1) + replan 收尾(2)` 的固定开销。在 1-3 工具的玩具任务上这直接**翻倍** LLM 调用数(T1-01 `2→5`、T5-01 `2→6`)。纯开销,零 verdict 变化。

### Finding 3 · 重任务反而更糟(T3-01/T6-01,+6)

ReAct 用 **4 次调用做完 11 个工具**:`[list_notes]` → `[read_note×5 并行]` → `[count_words×5 并行]` → `[final]`。一条 AIMessage 能携带多个独立 tool_call,这就是 ReAct 把观察攒在同一上下文里换来的**并行批处理**;轨迹里 read×5、count×5 整块连续就是它的签名(count 必在 read 后,5 个之间独立)。

plan-execute 用 **10 次调用做 12 个工具**,且 `list_notes` 调了**两次**。还原:planner 把"列标题"和"读+数"切到不同 plan step → 落到两个互不通气的 sub-ReAct → 步骤 2 的 sub-ReAct 拿到的是全新空白上下文(只有步骤描述、没有步骤 1 的 5 个标题)→ **重新 list_notes 认门**再读。

精校:单步**内部**的批处理是完好的(步骤 2 的 sub-ReAct 仍 read×5/count×5 各打一批);被破坏的是 **planner+replan 信封 + 跨步上下文断裂**。更准的说法:ReAct 跨工具批处理是因为观察共享一条上下文;naive plan-execute 按步切成独立 sub-agent,不显式穿结果就反复重新发现。

### Finding 4 · 不可能任务空转(T4-02,+5)

"上周三建的笔记"无元数据可查。ReAct 两步(`get_current_time>list_notes`)就识破收手;plan-execute 却 `...>search×3>read×5`——**对着注定失败的计划硬执行**。upfront planning 的暗面:它在执行揭示"做不到"之前就承诺了步骤。

### Finding 5 · replan 装了但没承重

两个探针里 replan 都跑了,但都只做两件无聊事——摘掉已完成步 + 提前收尾。它真正值钱的能力(执行揭示意外→重写剩余计划)**一次都没被触发**。单跑 T6-02 看得最清:planner 写出了干净的三步条件计划(步骤 2=if-found / 步骤 3=if-not-found),但步骤 1 的 sub-ReAct **越界**把 search→read→count 全做了,replan 第一次跑就 finished,步骤 2/3 从没执行。根因同 Finding 3:ReAct 执行器目标驱动、会越界,把 replan 的意义一起架空。

## 认知修正

### 修正 1 · 预判"价值曲线",实得"成本曲线"

开测前预判"planning 价值随复杂度上升"(对标 C3 warm_rate 带斜率曲线)。**数据把曲线反过来了**:价值恒零(任何复杂度档都没赢),只有成本随复杂度上升。因为这 16 个任务没一个能让贪心 ReAct 撞墙——要么直球短链,要么 ReAct 用"观察后再决策 + 并行批处理"就漂亮收掉。planning 的价值要在"步骤间有真依赖、贪心会选错"或"需要可检视计划给 HITL/合规"时才显形。平移 S14:"显式 planning 不是更高级,是 ReAct 撞墙后的解法;没撞墙就是纯成本。"

### 修正 2 · "塌缩"发生在执行期,不在规划期(对自己上一轮推断的修正)

我先前从 step=7 推断"planner 把分支塌缩成单步"。单跑数据证伪:**planner 没塌缩,写出了完整三步条件计划**;塌缩发生在**执行期**(sub-ReAct 越界)。显式 plan 产物是成立的——它可看、可检视(这正是 planning 的价值所在),只是被 ReAct 执行器架空成"可看不可控"。

## Agent 设计模式(拔高)

ReAct 和 Plan-and-Execute 是 agent 的两种**控制流模式**(类比 GoF 结构模式,但管"推理→行动"怎么编排),会组合、不互斥。

**ReAct 擅长**:观察驱动、中短工具链、需要看结果再分支的任务。本节玩具全是这种(T6-02 分支 ReAct 天生用观察后决策收掉)。弱点:长程贪心走偏、超长轨迹每步重发全历史费 token。

**Plan-Execute 擅长**:长程、可清晰分解、**且需要可检视/可审计计划产物**的任务。最后这点对 B 端/金融场景实在——计划作为产物意味着执行前可审批(HITL 门)、可留痕合规、可预算估算,这是玩具 eval 量不到、真实落地能压过开销的价值。弱点(已亲手测到):短任务纯开销、强分支计划易过期、planner 看不见未来时规划没意义。

**其他单 agent 推理/控制模式**(按"加了什么能力"分):

| 模式 | 加了什么 | 适合 | Java 类比 |
|---|---|---|---|
| **ReWOO** | 一次性规划全 DAG(带 `#E` 占位变量),执行不回头调 planner | 结构可预测、不分支、成本敏感 | Make/构建 DAG 先编译再跑 |
| **Reflexion** | 执行→自评→把教训写进记忆→重试 | 有可验证成功信号、重试能改善(带测试写码) | retry-with-backoff,backoff 换成存进记忆的复盘 |
| **Tree/Graph of Thoughts** | 多分支展开+打分+回溯(思路空间搜索) | 需前瞻回溯、贪心必败(数学/解谜) | 象棋引擎搜索树 |
| **LLM Compiler** | planner 产任务 DAG,调度器按依赖**并行派发** | 大量可并行独立子任务、延迟敏感 | Bazel/Gradle 并行跑无依赖 target |
| **Router / Workflow** | 分类器选路 / 预定义代码路径 | 边界清晰、类别已知(客服意图路由) | Strategy 模式 / dispatch table |

**LLM Compiler 正好治本节 Finding 3 的病**:naive plan-execute 把 ReAct 的并行批处理弄丢了,LLM Compiler 用显式 DAG 调度把并行又拿回来。Anthropic《Building Effective Agents》还把"workflow(预定义代码路径)"和"agent(模型自主导向)"分开,精神是"先问需不需要 agent"——很多任务一个 router+固定链就够。

注:**多 agent / subagent 编排(orchestrator-workers 等)属 C5**,本节只讲单 agent 内部的推理控制模式。

## 踩坑记录

### 坑 16 · ReAct 执行器越界 over-execute,架空 plan/replan
- **现象**:planner 写出多步(甚至带条件分支)计划,但执行只走了第一步、replan 立即 finished;后续步骤从不执行。T6-02 三步条件计划,步骤 2/3 没跑。
- **根因**:每个 plan step 用一整个 ReAct(`agent_graph.app`)执行;ReAct 是目标驱动、不是步骤原子,它把单步当目标自己跑到底,顺手把后续步骤的活也干了。
- **解决/方向**:把执行器约束成原子动作(一步一工具、不自带 ReAct 循环),或把每步结果显式穿进下一步上下文。属 context/编排工程 → **留 C6**。
- **教训**:plan-execute 的契约是"执行器只做被分配的那一步";用一个自主的 agent 当执行器会违约,计划退化成"可看不可控"的建议。

### 坑 17 · execute_step 不穿结果 → 跨步上下文断裂、重复发现
- **现象**:T3-01/T6-01 轨迹出现 `list_notes×2`,plan-execute 比 ReAct 多 6 次调用。
- **根因**:`execute_step` 只把**步骤描述**(`done = [s for s, _ in past_steps]`)传给下一个 sub-ReAct,没传上一步**结果**;sub-ReAct 上下文全新,继承不到已发现的标题,只能重新 list_notes。
- **解决/方向**:把 past_steps 的**结果**(不只描述)拼进 task_msg。同属 C6 编排工程。
- **教训**:ReAct 高效在于观察共享一条增长上下文;plan-execute 切成独立 sub-agent 时,跨步上下文穿透是必须显式做的工程,否则反复重新发现。

### 坑(预防)· DeepSeek 结构化输出 anyOf 不友好
- 用 `with_structured_output` 时刻意绕开 Union(replan 用 flat 三字段),并对 `parsed=None` 做兜底(整请求当单步 / 强制收尾)。本次未触发兜底,但若频繁触发即说明该路径不稳,改 prompt-and-parse。呼应坑 7。

## 局限 / C6 交接

1. **价值未显形是任务套缺陷,不是 planning 缺陷**:dataset 没有让贪心 ReAct 失败的样本。要看见 planning 价值,需一个"步骤间有真依赖、ReAct 会选错"的任务(本项目 5 笔记玩具造不出)。
2. **执行器契约问题留 C6**(坑 16/17 已记入跨会话记忆):atomic executor / 结果穿透两条改法都属 context-编排工程。若 C6 想真正逼出 replan,可先做一个"原子执行器"对照。
3. **token 绝对值未拉**(主动选择):成本只算到"模型调用次数",形状已定,绝对值是同形的具体数字。
4. **ReWOO / Reflexion / LLM Compiler 只讲未实现**:本节只搭了 Plan-and-Execute 一种探针。

## 下一步:C4-2 Skills

C4 下半场。方法定为 C(先就地读真 Skills 建概念,再在 DeepSeek/LangGraph 上写最小探针量 token 注入差),定位为"可迁移的 context-engineering 模式、能在任何 harness 上复刻"——重心落在造一个最小自己的渐进披露机制,并接 C3 context window 经济学(只加载 description vs 加载 body 的 token 差)。建议新开对话,开头先读 CLAUDE.md 存档点。

## 相关文件

- [[CLAUDE]] — 项目档案 + 第五阶段规划(C4-1 完成后第 14 节已更新)
- [[session-21-context-window]] — C3-3 / C3 收官(上一节)
- `code/langgraph-poc/agent_plan_execute.py` — 本节产出:Plan-and-Execute 探针(planner/executor/replan)
- `code/langgraph-poc/agent_graph.py` — 对照基线(纯 ReAct),并被本探针复用作每步执行器
- `code/langgraph-poc/run_eval.py` — 复用 AGENT_MODULE 切换跑对照
- `eval/dataset.yaml` — 增补 T6-01(heavy 顺序)/ T6-02(条件分支)两任务
