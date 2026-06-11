---
date: 2026-06-02
type: retrospective
tags: [Agent, AI, MultiAgent, Subagent, Supervisor, Isolation, LangGraph, DeepSeek, Eval]
project: ai-agent-learning
status: active
---

# Session 24 · C5-1 · 多 agent / Subagent 实操(Supervisor 真隔离)

C5 上半场。跨过 C4-1 划的那条界——从"同一 StateGraph 多 node、共享一条上下文"(C4),走到"**多个独立 context 的专门 subagent 协作**"(C5)。手搓一个最小 supervisor 拓扑(一个协调者 + searcher / reader_counter 两个专门 worker,真隔离),踩 C1 的同一份 `eval/dataset.yaml`,跟纯 ReAct(`agent_graph.py`)和 C4-1 plan-execute(`agent_plan_execute.py`)做**三方对照**。

**结论先行**:在这套 5 笔记玩具上,多 agent 的 **quality 差落在模型噪声里**(三方都在某处抖),但**成本差是稳的、大的、单向的**——multi 总调用 2.78× ReAct、cache 命中最低(0.74 vs 0.89)。它买不到任何可测质量,却稳定大幅更贵,外加一个别人没有的**概率性违规模式**(专门 worker 蒙眼越界)。把 S14"多 agent 是撞墙后的解法"顶到最强版本:**没撞墙时,多 agent 不只是惰性开销,还会主动倒打一耙。**

## 本节目标

1. 把"真 subagent"与 C4-1 的 executor、与 S14 的 OpenClaw 架构划清边界:独立 context 到底独立在哪。
2. 在 LangGraph 上手搓最小 supervisor 拓扑(动态委派 + 真隔离),看见隔离的三条边界。
3. 数据回扣:multi vs ReAct vs plan-execute 跑同一 dataset,对比 step / trajectory / verdict / cache。
4. 拔高:supervisor / network / hierarchical 三种拓扑归位(后两者只讲),结合 B 端/金融场景说清各自适用。

## 核心机制(讲解)

### 真 subagent 的"独立 context"——四条轴

不是一句"独立",拆成四条可检视的轴,才知道哪条是承重的,也才说得清和 C4-1 的差:

| 轴 | 含义 | C4-1 状态 |
|---|---|---|
| 独立 message history | 子在自己的 message 列表里跑完整循环,父不持有 | 机械上做到(副产),但被坑 17 想消除 |
| 独立 system prompt / 角色 | 子有自己的人设和职责边界 | ❌ 执行器是通用 ReAct,无身份 |
| 独立工具子集 | 子只 bind 自己该用的工具 | ❌ 全工具 |
| 结果边界(隔离) | 父只拿子的最终产物,看不见子的中间 tool_calls | ❌ 反着做:子轨迹全 merge 进父 |

**和 C4-1 executor 的本质区别**:C4-1 把同一个通用 `agent_graph.app` 当**无状态执行原语**反复 invoke——独立 message history 是副产、且坑 17 里被当 bug 想修掉(想**减少**隔离)。C5 把隔离**当设计意图用好**:每个 worker 有独立身份 + 独立工具子集 + 结果只回产物不回过程。

Java 类比:C4-1 的 executor 像反复 `new` 同一个无状态 util 跑活、跑完把它全部内部日志拷回主线程栈;C5 的 subagent 像把活委派给一个有自己职责、自己私有字段、自己 logger 的专门 service,它跑完只 `return` 一个结果对象,主线程拿不到它的内部调用栈——这个"拿不到"就是隔离,是设计不是疏忽。

**和 S14 OpenClaw 的边界**:S14 是读架构(Gateway 路由 / Orchestrator 中心化 / Blackboard 共享态+锁)。C5-1 是亲手搭最小一种(supervisor = orchestrator-workers),把"隔离=本质"从一句话量成数。

### supervisor vs C4-1 planner(核心对照轴)

- **C4-1 planner**:静态线性切步——一次切好 `plan: list[str]`,executor 顺序消费。
- **supervisor**:动态委派——每轮看已有 worker 报告,再决定下一个 worker 或收尾。

Java 类比:planner ≈ 预编译出固定执行计划再跑;supervisor ≈ 运行时调度器,每个 tick 看中间结果再 dispatch service。

### 真隔离 + 可比测量的【解耦】(本节关键工程点)

张力:run_eval 的 `extract_trajectory` 从父 `messages` 读工具名;真隔离下父 messages 不该含 worker 工具调用,尺会瞎。解法是复刻 C4-1 + C4-2 Finding 4 的认知:

- **活上下文真隔离**:supervisor 这个 LLM 全程只喂 `worker_reports` 摘要(`searcher 执行「…」→ 结果`),永不喂 worker 原始 tool 消息。隔离落在"喂给 LLM 的内容"这一层,是真的(同 C4-1 replan 只读 past_steps 摘要、不读 messages)。
- **最终 messages 为测量合并**:worker 真实工具轨迹仍并入 `messages`,只为 extract_* 读得到,不再喂任何 LLM。
- 故这次合并是**测量产物**,不破坏隔离——因为 supervisor 从不消费它(正是 C4-2 Finding 4"双付是探针产物"的复刻)。

两条互不相通的信息管道(`worker_reports` 给 LLM / `messages` 给尺)是真隔离能成立的物理基础。

## 关键设计决策

1. **拓扑 = supervisor 起步**;network / hierarchical 只讲不做(玩具偏重,且范围纪律)。
2. **角色切分轴 = searcher / reader_counter**,各只 bind 工具子集:
   - searcher:`list_notes` / `search_notes` / `get_current_time`(查外部状态不改);
   - reader_counter:`read_note` / `count_words`(读正文 + 计算);
   - supervisor 不 bind 任何工具,纯编排(结构化输出做路由)。
3. **结果真隔离**:worker 只回一句结果给 supervisor(经 `worker_reports`),不回过程。
4. **手搓**:每个 worker 编译成独立 ReAct `app`(与 agent_graph 同构),不用 `langgraph-supervisor` 预制件(看清机制纪律,同 C4-1 不用 create_agent)。
5. **flat 路由 schema 不用 Union**:`next/task/final` 三字段,绕 DeepSeek anyOf(复用坑 7)。
6. **复用 run_eval 的 AGENT_MODULE 切换**:`AGENT_MODULE=agent_multi` 零代码改动出 `baseline-multi-*.json`(C2 机制直接复用)。
7. **测量解耦**:`worker_reports`(供 LLM)与 `messages`(供尺)双管道;supervisor 路由 usage 记进无 tool_calls 的 `_accounting_msg`(成本计入、trajectory 不污染,同 C4-1)。

## 关键代码

工厂造独立 context 的专门 subagent(独立 app):

```python
def build_worker(tool_subset, system_prompt):
    """给定工具子集 + 专属 system prompt,编译出独立 ReAct 子图。
    与 agent_graph 同构,区别只在:只 bind 子集 + 有专属人设。"""
    model_with_tools = model.bind_tools(tool_subset)
    async def call_llm(state):
        msgs = state["messages"]
        if not msgs or not isinstance(msgs[0], SystemMessage):
            msgs = [SystemMessage(content=system_prompt)] + msgs   # 人设置顶注入、不写回 state
        return {"messages": [await model_with_tools.ainvoke(msgs)]}
    # ... llm↔tools 循环,同 agent_graph
    return g.compile()

searcher_app       = build_worker([list_notes, search_notes, get_current_time], SEARCHER_SYS)
reader_counter_app = build_worker([read_note, count_words], READER_COUNTER_SYS)
```

worker 节点——真隔离的心脏:

```python
async def worker_step(state):
    sub = await WORKERS[state["next"]].ainvoke(            # ① 独立 message history:只收一句自包含 task
        {"messages": [HumanMessage(content=state["task"])]}, {"recursion_limit": 25})
    result = sub["messages"][-1].content
    worker_traj = [m for m in sub["messages"] if not isinstance(m, HumanMessage)]
    return {"worker_reports": [(state["next"], state["task"], result)],  # ③ supervisor 只拿 result
            "messages": worker_traj}                                      #    轨迹只进 messages,不回喂 supervisor
```

dataset 复用 C1 原样,仅给 T6-02 加 `repeat: 3`(确认负翻转是结构还是噪声)。

## 结果(Findings)

三方聚合(第二次跑,T6-02 与 T2-01 均 repeat×3,total_runs=20):

```
            总调用(Σsteps)   avg cache 命中   verdict
 react           60            0.89          16/20  ┐
 plan-execute    125           0.83          17/20  ├ quality 在噪声内
 multi           167           0.74          15/20  ┘
   multi/react = 2.78×   multi/plan = 1.34×
```

逐任务 step delta(multi − react)关键行:

```
 T1/T2 普通      Δ +3~+5  (supervisor 固定信封比 plan 的 +3 更厚)
 T2-03           Δ +8
 T3-02           Δ +9
 T6-01           Δ +13   ★同任务跨 run 17↔10 步(见 Finding 3)
 T3-03           Δ +21   ★最大爆炸,串行化 + 失去批处理
```

### Finding 1(头条 + 自我修正)· "唯一负翻转"被复跑证伪,降级为"最高违规率"

单跑时头条是"multi 是唯一负向翻转拓扑"(T6-02 pass→fail)。**repeat=3 推翻了"唯一"**:

```
T6-02 repeat=3:
  plan : 3/3 pass   ← 唯一稳的(静态计划=工具纪律)
  react: 2/3 pass   ['fail','pass','pass']  ← 也抖
  multi: 1/3 pass   ['pass','fail','fail']  ← 抖得最狠
```

单跑那次恰好抓到 react 落 pass、multi 落 fail,看着像"multi 独自退化"。分布一拉,**react 也会 fail T6-02**——只是机制不同。这是 S10 坑("看分布别看单次")在本节现场兑现,我自己上一轮就踩了它。**诚实记:单跑的"唯一负翻转"是采样产物,不是结构事实。**

### Finding 2(头条机制)· T6-02 双 failure-mode,三 agent 各踩各的

| agent | T6-02 怎么 fail | 频率 |
|---|---|---|
| plan | 不 fail。静态计划钉死 search→read→count,既不欠做也不越界 | 0/3 |
| react | **欠做**:fail 那次 `[search_notes,read_note,read_note]`,没调 count_words 就收手 | 1/3 |
| multi | **越界**:fail 两次都是 searcher 伸手抓了禁用的 `list_notes` | 2/3 |

发现 1 的措辞由此精修:不是"唯一负翻转",而是**专门化把违规变成了一个概率事件**——searcher ~2/3 概率去抓它的招牌工具 `list_notes`,1/3 恰好直接挑 search_notes 就过了。

**深层机制(可迁移,对金融合规有用)**:禁用约束 `不准用 list_notes` 活在**任务全局**(eval 层,概念上等价于 supervisor 该守的规矩);真正选工具的是被隔离的 searcher,它只收一句自包含 task,**看不见任何全局约束**(隔离①的代价)。于是:**隔离把全局约束降级成了"概率性遵守"**——是否违规取决于被隔离的 worker 这次碰巧守不守一条它看不见的规矩。一句话:**隔离对"上下文卫生"是优点,对"全局约束传播"是缺点**。跨整个任务的约束(金融合规红线"绝不做 X")必须显式塞进**每一次**委派的 task 字符串,否则 worker 蒙眼违规;概率性违规比确定性违规更难抓。

### Finding 3(确认)· 拆解粒度概率性、且支配成本

multi 的 **T6-01 第二跑 10 步**(`list_notes,read×5,count×5` 批处理),**第一跑 17 步**(read/count 一对对串行)。同任务、同代码,10 vs 17,差在 supervisor 这次把"读+数全部"一把派给一个 worker(内部批处理),还是一篇篇派(N 次冷启 + N 轮路由)。**粒度是概率掷出来的,且它支配成本**——这是 S14"N 倍成本"的精修版:不是恒定 N×,是"**当 orchestrator 过度拆解时才 N×**,而它怎么拆是概率性的"(呼应 S10)。这条有跨 run 同任务对照撑着,是本节最实的发现。

(对照:T3-03 两跑都 25 步——supervisor 在该任务上稳定过度拆解;T6-01 在批处理/串行间摇摆。)

### Finding 4(接 C3)· 隔离有 cache 代价,给 C5-2 HermesAgent 埋钩

multi 平均命中 **0.74**、最低 **0.60**,三者垫底(ReAct 0.89 > plan 0.83 > multi 0.74)。看 multi 每行首调用常是 `0/533`/`384/483`——**每次 spin up 一个 worker,都是一段全新前缀(它的 system + task),冷启 cache miss**。因果链:**真隔离 = 设计上的前缀抖动 = 牺牲跨调用 cache 热度**(C3-2"别抖前缀伤冷启"的镜像)。这正是 C4-2 记的 HermesAgent 设计点(skill 塞进 user 消息以**不**让 prefix cache 失效)要对治的病灶,只不过这里抖前缀的是"多 agent 拓扑本身"——**C5-2 讲 HermesAgent 时,这个 0.74 就是实测靶子**。

### Finding 5 · 专门化偏置工具分布(searcher 越界是系统性脾性)

searcher 系统性偏爱 `list_notes`:T1-03 / T2-01 / T2-02 / T4-01 / T4-03 / T5-01 / T6-02 里要么用 list 替掉 search、要么 list+search 都打;而单 ReAct 在这些任务上几乎只挑 `search_notes`。机制:supervisor 派给 searcher 的 task("找关于 X 的笔记")比用户原话更开放,加上 searcher 人设是"我负责列目录/搜/查时间"——**它的身份把 `list_notes` 变成默认"先认门"动作**。专门化不是免费的:worker 身份会偏置选工具行为。

### Finding 6(假设验证)· 坑 17 结构性堵上、坑 16 免疫但失去意义

- **假设 1(免疫坑 17 跨步重发现):机制对、净效果错**。reader_counter 工具集里没 `list_notes`,结构性堵死了"读之前重新 list"那条路(从不重 list);但 searcher 因 over-explore(Finding 5)把 list 总数**抬高**了。坑 17 堵上、浪费换了个入口冒出来。
- **假设 2(免疫坑 16 执行器越界架空 replan):成立但没救场**。multi 无静态计划可被架空,坑 16 结构上消失;但 T6-02 换了个新姿势 fail(Finding 2 的越界)。**用坑 16 换来了坑 18**(专门 worker 蒙眼越界/over-explore)。

### Finding 7(诚实地板)· 没有 agent 对模型概率性免疫

plan 这次 **T2-02 fail**(`[search_notes]` 就收手、欠做 read+count),上一跑还 pass。**三方都在某处抖**:react(T6-02 欠做 / T4-02 摇摆)、plan(T2-02 欠做)、multi(T6-02 越界 / 拆解粒度)。所以三者 quality 差**落在模型噪声里**——耐用的差异只剩成本与 cache。

## 认知修正

### 修正 1 · 单跑"唯一负翻转" → 复跑"最高违规率 + 概率性违规"
见 Finding 1。元教训:这正是本项目坚持 repeat/看分布的理由,单跑头条会过度戏剧化。复跑弱了头条的戏剧性,却强了结论可信度。

### 修正 2 · C4-1 机器是"惰性开销",C5-1 机器会"主动 backfire"
C4-1:显式 planning 价值恒零、纯成本(0 翻转,机器空转不改结果)。C5-1 多挖一层:**隔离会把 actor 和它该守的全局约束切到边界两侧**,于是机器不只是惰性,还会概率性帮倒忙(Finding 2)。这是 multi-agent 独有、可迁移、对金融合规直接有用的设计教训。

### 修正 3 · "隔离"是双刃,收益与代价同源
伤这套玩具的三件事,恰是规模化救场的三件事:隔离(这里是 cache 代价)= 规模化的上下文污染防护;工具子集(这里害 T6-02 违规)= 规模化的 prompt 爆炸防护;专门化(这里偏置工具分布)= 规模化的职责清晰。玩具太小,只够看见成本、看不见收益(同 C4-1"价值未显形是任务套缺陷")。

## 多 agent 拓扑归位(拔高:supervisor 已做,后两者只讲)

三种拓扑按"谁决定下一步交给谁"分,会组合、不互斥(承 C4-1 控制流模式的讲法):

| 拓扑 | 机制 | 适合 | Java 类比 | B 端/金融落地 |
|---|---|---|---|---|
| **Supervisor**(本节做) | 中心 orchestrator 动态委派给专门 worker,worker 互不通气、只回结果给中心 | 子任务可清晰分类、需要中心仲裁/审计 | 项目经理派活 / 中心调度器 dispatch service | ✅ 中心化好审计、好加 HITL 门;约束须由 supervisor 逐次注入每个 worker(Finding 2) |
| **Network**(只讲) | 去中心,agent 之间直接 handoff(如 Swarm),谁都能把控制权交给谁 | 流程动态、难预先定中心、agent 对等协作 | 对等 actor 互发消息 / 无中心的 saga | ⚠️ 难审计、控制流发散,金融场景慎用 |
| **Hierarchical**(只讲) | 团队套团队:顶层 supervisor 管若干子 supervisor,每个子 supervisor 再管一组 worker | 超大规模、领域可分层(每域一个团队) | 多级管理层 / 微服务域内再分组 | ⚠️ N×N 成本与协同复杂度叠加,撞墙够狠才值得 |

S14 的三协同模式(Orchestrator / Gateway / Blackboard)是另一切法(按"协同机制"而非"控制流拓扑"):Supervisor ≈ Orchestrator 中心化;Blackboard(共享态+锁,Java 类比多线程共享内存+锁)与 Gateway(消息路由)是正交的协同/通信机制,可叠在任一拓扑上。本节只做 supervisor + 真隔离结果回流,未碰 Blackboard 式共享态。

## 踩坑记录

### 坑 18 · 专门 worker 蒙眼越界 / over-explore,把全局约束降级成概率遵守
- **现象**:T6-02 multi 1/3 pass;fail 两次都是 searcher 抓了禁用的 `list_notes`。searcher 跨多任务系统性偏爱 list_notes(替/加在 search 之外)。
- **根因**:(a) 禁用约束在任务全局,选工具的 searcher 被隔离、看不见它;(b) searcher 人设"列目录/搜/查时间"把 list_notes 偏置成默认认门动作;委派 task 比用户原话更开放,放大了越界。
- **解决/方向**:全局约束(尤其合规红线)显式注入**每一次** worker task;或收紧 worker 工具子集 / 人设。属编排工程。
- **教训**:**隔离对上下文卫生是优点,对全局约束传播是缺点**。被隔离的 actor 只会守它看得见的规矩;它看不见的约束被降级成"概率性遵守",比确定性违规更难抓。

### 坑(方法学)· 单跑 verdict 会过度戏剧化,必须看分布
- **现象**:单跑得"multi 唯一负翻转"头条;repeat=3 后 react 也 fail T6-02、plan 转头 fail T2-02,头条被证伪。
- **根因**:DeepSeek 行为概率性(欠做/越界都按概率发生),单跑是一次采样。
- **解决**:关键判别任务上 `repeat: 3`(runner 已支持,零改动);verdict 差先按分布读,quality 差落在噪声里就别当结构信号,只信成本/cache 这类稳的。
- **教训**:S10"看分布别看单次"再次兑现。复跑弱头条戏剧性、强结论可信度——这就是 repeat 的作用。

## 局限 / C5-2·C6 交接

1. **价值未显形仍是任务套缺陷**(同 C4-1/C4-2):dataset 没有让单 agent 撞墙(无上下文污染/prompt 爆炸/职责严重混杂三信号)的样本,故只量到多 agent 的成本、量不到收益。要看见收益需"上下文会互相串味、或 prompt 必然膨胀"的任务。
2. **隔离探针(决策 3 第二步)留 C5-2**:本节用"测量解耦"两条管道间接证明隔离;C5-2 要直接量反事实——若 supervisor 真去消费 worker 原始轨迹(不压缩),父 context token 涨多少。接 C3"装了多少"轴。
3. **HermesAgent 自创 skill 学习闭环(C4-2 留的接口)留 C5-2**:作为收尾拔高视角,且 Finding 4 的 0.74 cache 是它"加载不破坏缓存"设计的实测靶子。
4. **Blackboard / network / hierarchical 只讲未做**:本节只搭 supervisor 一种 + 真隔离结果回流。
5. **token 绝对值未拉**(同 C4-1 主动选择):成本只算到"模型调用次数",形状已定。

## C5 进度
- [x] **C5-1 · Supervisor 真隔离**(本节):手搓 supervisor + searcher/reader_counter,三方对照,7 个 finding + 坑 18。
- [ ] **C5-2 · 隔离探针 + 拓扑深化 + HermesAgent 拔高**(C6 时新开对话启动)。

## 下一步:C5-2 / C6

按规划,C5-2(隔离探针量父 context token + network/hierarchical 结合场景深化 + HermesAgent 自创 skill 收尾拔高)与 C6(三大 Engineering 系统化)在 C6 启动时新开对话一并安排。本节留的明确接口:隔离反事实探针(决策 3 第二步)、HermesAgent 学习闭环(对治 Finding 4 的 cache 代价)。

## 相关文件

- [[CLAUDE]] — 项目档案 + 第五阶段规划(C5-1 完成后第 14 节已更新)
- [[session-23-skills]] — C4-2 / C4 收官(上一节)
- [[session-22-planning]] — C4-1,本节的直接前驱(supervisor vs planner 对照)
- `code/langgraph-poc/agent_multi.py` — 本节产出:Supervisor 真隔离探针(supervisor + searcher/reader_counter)
- `code/langgraph-poc/agent_graph.py` — 对照基线(纯 ReAct),并被 worker 工厂同构复用
- `code/langgraph-poc/agent_plan_execute.py` — C4-1 对照(同图多 node plan-execute)
- `code/langgraph-poc/run_eval.py` — 复用 AGENT_MODULE 切换跑三方对照
- `eval/dataset.yaml` — T6-02 加 `repeat: 3`(确认负翻转分布)
- 参考:LangGraph 多 agent 文档(supervisor/network/hierarchical)、S14 OpenClaw 架构分析
- [[session-25-isolation-probe-topology]]
