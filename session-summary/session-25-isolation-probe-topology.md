---
date: 2026-06-02
type: retrospective
tags: [Agent, AI, MultiAgent, Subagent, Isolation, ContextEngineering, Topology, HermesAgent, LangGraph, DeepSeek]
project: ai-agent-learning
status: active
---

# Session 25 · C5-2 · 隔离探针 + 拓扑深化 + HermesAgent 拔高（C5 收口）

C5 下半场,收口。C5-1 量了隔离的**代价**(cache 0.89→0.74);本节量**收益**(supervisor context 经济学),并补两个纯讲解模块(network/hierarchical 结合金融场景、HermesAgent 自创 skill 拔高)。

**结论先行**:隔离探针把 C5"收益与代价同源"钉成两个数——**代价 = 前缀抖动致 cache 掉到 0.74(C5-1);收益 = supervisor 边际 context 省 3.2x、累计省 ~2.1x(本节)**。收益形状**和 C4-2 渐进披露同形**:隔离不是 O(1),是"更缓的线性",省幅 = report:trajectory 体量比,正如 C4-2 省幅 = description:body 比值——同一条 context 压缩原理,第三次现身(C3 装多少 / C4-2 skill 描述层 / C5-2 多 agent 结果回流)。

## 本节目标

1. 隔离探针(决策 3 第二步):直接量反事实——supervisor 看压缩报告 vs 看完整 worker 轨迹,context token 差多少、随 worker 数怎么涨。接 C3"装了多少"轴。
2. network / hierarchical 拓扑深化:只讲,结合 B 端/金融场景说清各自适用与禁忌。
3. HermesAgent 自创 skill 闭环:收尾拔高,接 C5-1 Finding 4 的 cache 病灶。

## 核心机制(讲解)

### 隔离探针:量"收益侧"

C5-1 用"测量解耦双管道"间接证明隔离;本节直接量反事实。两版 supervisor context **单一变量**(只差 worker 信息粒度,SUPERVISOR_SYS/用户请求/累积条数 k 两版逐字一致):

- **ISOLATED**(真隔离,= agent_multi 现行):supervisor 只看 `worker_reports`(一行 `worker 执行「task」→ result`)。
- **LEAKY**(不隔离,反事实):supervisor 看完整 worker 轨迹(tool_call 入参 + `read_note` 吐回的整篇笔记正文 + ToolMessage)。

工程(单一变量卡死):harvest 先跑一次真 worker 落盘真实量级(read_note 正文是 token 沉没点,合成会假);`flatten_trajectory` 跳过注入给 worker 的 HumanMessage(supervisor 本就知道,不算泄漏增量);`measure_input_tokens` 直连 model 发 max_tokens=1 取 `usage_metadata.input_tokens`(vendor 真实计的 prompt token,复用 C3-2 坑 12"流式下只有 usage_metadata"、C4-2 measure 法)。

Java 类比:ISOLATED 像 service 间只传瘦 DTO;LEAKY 像把每个 service 的完整内部调用栈+日志拼进调用方上下文,且每次调用全量重传——栈越深、传得越胖。

## 结果(Findings)

harvest(T3-03"按字数排序",6 worker):

```
worker          report字符  trajectory字符  比值
searcher           75          222          3.0x
reader_counter     92~124      447~561      4.3~4.9x  ← 轨迹压着整篇笔记正文(token 沉没点)
```

探针 token 曲线(input_tokens,直连 model 真实计):

```
 k |  ISOLATED |  LEAKY  | ratio | Δ(leaky-iso)
 1 |    206    |   262   | 1.27x |   +56
 2 |    269    |   465   | 1.73x |  +196
 3 |    338    |   694   | 2.05x |  +356
 4 |    403    |   907   | 2.25x |  +504
 5 |    463    |  1101   | 2.38x |  +638
 6 |    533    |  1313   | 2.46x |  +780
 斜率: ISOLATED +65.4 / LEAKY +210.2 tok/worker → 斜率比 3.2x
```

### Finding 1(预测命中)· 隔离不是 O(1),是"更缓的线性",省幅 3.2x

两版都随 k 线性涨,ISOLATED 没被摁成常数(206→533)。**直接证伪"隔离=O(1)省心"的浪漫想象**,和 C4-2"渐进披露不是平、是更缓线性"完全同形。机制同:每多一个 worker,supervisor context 都得累加一条,只是累加的胖瘦不同。**斜率比 3.2x = 隔离在"装多少"上的纯边际省幅**(剥掉固定信封后,每 worker 报告 65 tok vs 全轨迹 210 tok)。

### Finding 2 · ratio 随 k 单调爬升(1.27→2.46),不收敛到固定倍数 → 收益随规模放大

k=1 ratio 只 1.27x,因两版共享一大块固定成本(SUPERVISOR_SYS+用户请求≈180 tok 的"信封")稀释了倍数;k 越大,可变部分占比越高、信封被摊薄,ratio 逼近斜率比 3.2x。**推论:worker 越多/任务越复杂,隔离相对收益越大**——玩具只到 6 worker,真实系统几十上百时 ratio 贴 3.2x 甚至更高。把"隔离收益随规模放大"从直觉变成曲线。

### Finding 3 · 单点 2.5x 严重低估,真实代价是 O(N²)

LLM 调用无状态,supervisor 跑完整任务调 N 次、每次重发至今全部 worker 信息。真实账是 Σ_k:
- ISOLATED 累计 ≈ 2212 tok / LEAKY 累计 ≈ 4742 tok → **跨任务 2.1x prompt token**。
- 量级是 O(N²)(每轮线性 × N 轮),worker 一多平方级拉开。单看末次调用 2.5x 完全藏住这个陡度。

### Finding 4(健康信号)· 收益的前提是 worker 自身压缩纪律好
worker report 都压得短(75~124 字符),所以 ISOLATED 斜率低、省幅是真的。**反推:若 worker 报告啰嗦,ISOLATED 斜率会被抬高、省幅缩水**——隔离的收益不是白来的,取决于 worker 回报时的压缩纪律。这是探针顺带证伪掉的一个隐患(没发生,但点明了边界)。

## 拓扑深化(讲解:network / hierarchical,只讲不做)

判别轴 = "谁决定下一步交给谁"(决定控制流形状、可不可审计)。

| | 控制流 | 可审计 | 坑 18(全局约束) | 成本 | 金融默认 |
|---|---|---|---|---|---|
| **Supervisor**(C5-1 已做) | 星型(中心一点路由) | ✅ 中心一点 | 须逐 worker 注入红线 | 2.78×(实测) | ✅ 首选 |
| **Network**(Swarm 式 handoff) | 网状(链运行时长出) | ❌ 无中心点回答完整路径 | 无中心角色可守,最差 | 中 | ⚠️ 避免 |
| **Hierarchical**(团队套团队) | 树型(supervisor 递归) | ✅ 每层一点 | 合规可自成一团队,最好 | N×N | ✅ 够大才上 |

- **Supervisor**:控制流收敛一点→天然可审计、易插 HITL 门;金融软肋是坑 18(全局红线须逐 worker 注入)。
- **Network**:适合动态对等协作(多专家会诊式 handoff);金融慎用——控制流发散难审计,且**没有能持有全局约束的中心角色**,坑 18 放大到最差。默认不选,除非低风险内部流程。
- **Hierarchical**:适合超大规模 + 领域可分层(投研:市场数据团队/风险团队/合规团队各自域内编排)。**对坑 18 反而最好治**:合规自成一个团队、红线收进一个域统一守,而非散落每个 worker;每层一个决策点,可审计在每层成立。代价 N×N(单层已 2.78×,再套乘起来)——撞墙够狠 + 域边界够清才值得。

与 S14 三协同模式(Orchestrator/Gateway/Blackboard)正交:上面按"控制流拓扑"切,S14 按"协同机制"切。Supervisor ≈ Orchestrator 中心化;**Blackboard(共享态+锁,Java 类比=多线程共享内存+锁)/ Gateway(消息路由)是可叠在任一拓扑上的通信层**。C5 全程做 supervisor + 真隔离结果回流,**没碰共享态**(并发写冲突/锁是另一条腿,留更后)。

## HermesAgent 自创 skill 闭环(拔高,接 Finding 4)

### 从"用 skill"到"长出 skill"

C4-2 的 skill 是人写、agent 调用;HermesAgent 翻转方向——**agent 从执行经验自创 skill**:遇复杂任务→摸索做完→反思"可复用吗"→固化成 skill→下次同类直接加载。

Java 类比:不是调现成库,是 **JIT 编译**——运行时把反复跑的热路径编译成可复用优化产物,下次直接走编译版,不再解释执行。Hermes 把"解释执行的探索"编译成"一条 skill"。

**与 C5 多 agent 的连接(自主性谱系)**:C5-1 supervisor 自主决定**委派给谁**(运行时调度);HermesAgent 自主决定**沉淀什么经验为能力**(运行时学习)。二者叠加 = 既能动态分工、又能从分工经验长出新 skill 的自组织系统。frontier。

### 治 C5-1 Finding 4 的 cache 病灶(埋靶兑现)

C4-2 记的 HermesAgent 设计点:**skill 注入 user 消息而非 system prompt,以"不"让 prefix cache 失效**。C5-1 Finding 4 给了它实测病灶:multi-agent cache 0.74/最低 0.60,根因是每 spin up 一个 worker 都是全新前缀、冷启 miss(前缀抖动)。

**可落地修法(应用到 agent_multi)**:现在 `build_worker` 把 SEARCHER_SYS/READER_COUNTER_SYS 当 system 置顶——本是稳定前缀、本该命中 cache;真正抖前缀的是每次不同的 task 字符串。按 Hermes 原则,**worker 稳定人设保持在前缀、变动 task 严格放后缀,且同一 worker 多次调用共享前缀**,searcher/reader_counter 各自前缀就能跨调用复用,0.74 有救。三点连成线:抽象原则(不抖前缀)↔ 实测病灶(0.74)↔ 落地修法(人设进前缀/task 进后缀/同 worker 复用前缀)。

### 金融反信号(承 S14"先质疑需不需要")

- **可审计性倒挂**:agent 自创的 skill 没人 review 过,破坏金融"决策可追溯到人批准规则"。
- **概率性固化**:C5-1 已测单层 supervisor 就有概率性违规(坑 18);再让 agent 自主沉淀 skill = 让概率行为固化成持久能力,错误 skill 被反复复用,比单次错更难抓。
- **落地姿势**:金融里"自创 skill"应做成 **HITL 中转**(agent 提议→人 review→入库),而非 agent 直接自加载——把学习闭环改成人审闭环,保住可审计。
- 收束:**HermesAgent 是自主性前沿,但金融约束(可审计/确定性)把"自主"降级成"提议+人审"——又是 S13"约束决定架构"。同一能力,低风险全自主、金融半自主,架构由约束定不由能力定。**

## 认知修正 / 沉淀

### 修正 1 · "隔离=省心 O(1)"是错的,隔离是"更缓的线性"
见 Finding 1。隔离本质是 supervisor 上下文的一次 compaction(每 worker 从 O(完整轨迹) 压到 O(一行报告)),边际省 3.2x,但仍随 worker 数线性涨——不存在"上了隔离 context 就不涨"。

### 修正 2 · C5"收益与代价同源"被量成两个数,且收益复用 C4-2 骨架
代价 = cache 0.74(C5-1 Finding 4,前缀抖动);收益 = 边际 context 省 3.2x(本节)。收益形状 = C4-2 渐进披露(report:trajectory ≈ desc:body)。**同一条 context 压缩原理第三次现身**:C3(装多少)/ C4-2(skill 描述层)/ C5-2(多 agent 结果回流)——三处位置不同,机制同。

### 修正 3 · 架构由约束定,不由能力定(贯穿三拓扑 + HermesAgent)
金融的可审计/确定性约束,把拓扑选择(supervisor/hierarchical 优于 network)和自主性程度(HermesAgent 降级成人审)都钉死了。能力越前沿,越要先问约束允不允许——S13/S14 纪律在 C5 收口处再兑现。

## 局限 / 交接

1. **价值未显形仍是任务套缺陷**(贯穿 C4-1/C4-2/C5-1/C5-2):dataset 没有让单 agent 撞墙的样本,故收益侧只能量 token 经济学(本节),质量侧(supervisor 被全轨迹"污染"是否答更差)在 6-worker 玩具上必然 null,故决策 3 的 leaky-eval 主动免掉(预期内 null 不增信息)。要看见质量收益需"上下文会互相串味/prompt 必然膨胀"的任务。
2. **Finding 4 落地修法(人设进前缀/task 进后缀)未实做**:本节只讲、给了修法,未改 agent_multi 重测 cache。可作 C5 的延伸小实验或留 C6。
3. **共享态(Blackboard)/ network / hierarchical 只讲未做**:C5 全程 supervisor + 真隔离结果回流一种。并发写冲突/锁是另一条腿。
4. **HITL 化的自创 skill 闭环未实做**:金融落地姿势只讲了原则。

## C5 进度(收口)
- [x] **C5-1 · Supervisor 真隔离**(session-24):手搓 supervisor + searcher/reader_counter,三方对照,7 finding + 坑 18。
- [x] **C5-2 · 隔离探针 + 拓扑深化 + HermesAgent 拔高**(本节):收益侧 token 经济学(省 3.2x,接 C3/C4-2)、network/hierarchical 结合金融、HermesAgent 治 Finding 4。
- **C5 完成。** 第五阶段剩 C6(三大 Engineering 系统化)。

## 下一步:C6

C6(三大 Engineering 系统化)于启动时新开对话。本节留的明确延伸:Finding 4 落地修法重测 cache、共享态/network/hierarchical 实操、HITL 化自创 skill 闭环——按需取舍,非必做。

## 相关文件

- [[CLAUDE]] — 项目档案 + 第五阶段规划(C5 收口后第 14 节已更新)
- [[session-24-multi-agent-subagent]] — C5-1,本节直接前驱(supervisor 真隔离 + Finding 4 埋靶)
- [[session-23-skills]] — C4-2(渐进披露 desc:body,本节收益形状与之同形)
- `code/langgraph-poc/harvest_isolation.py` — 本节产出:harvest 真 worker 数据(ISOLATED 报告 + LEAKY 完整轨迹)
- `code/langgraph-poc/probe_isolation.py` — 本节产出:隔离探针(supervisor context token 两版曲线)
- `code/langgraph-poc/agent_multi.py` — C5-1 被探针复用(SUPERVISOR_SYS / worker apps)
- 参考:LangGraph 多 agent 拓扑文档、S14 OpenClaw 架构、HermesAgent 自创 skill 机制
