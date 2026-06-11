---
date: 2026-06-04
type: retrospective
tags: [Agent, AI, ContextEngineering, KVCache, ProgressiveDisclosure, Skills, Retrieval, ContextRot, LangGraph, DeepSeek]
project: ai-agent-learning
status: active
---

# Session 26 · C6-1 · Context Engineering 工程层系统化（三探针 + 四轴收口）

C6 第一块。C3 已系统化 Context 的**机制层**（window/cache/rot），§14.2 明确"**工程层（编排）留 C6**"。本节用三个新探针把工程层补齐，并把散落在 C3/C4-2/C5-2 的"同一条 context 压缩原理三处现身"收成一个统一框架。

**结论先行**：Context 编排可拆成**四根决策轴**，本节给四根全部补上实测点，并钉出两条贯穿规律——(1) **体量比律**在"进多少"（轴③）和"前缀布局"（轴④）都现身；(2) 四种节流分**无损**（cache/压缩/脚本）与**有损**（检索/取舍）两类，只有有损那根需要额外配召回度量。Context Engineering 工程层系统化到此完成。

## 本节目标

1. 把 C3（装多少）/ C4-2（渐进披露 desc:body）/ C5-2（隔离 report:trajectory）三处压缩收成统一 Context 编排框架（含 mermaid）。
2. 三探针兑现留下的接口、补齐框架未量过的轴：
   - C6-1a：前缀稳定性 → cache（轴④，兑现 C5-2 Finding 4 cache 修法）
   - C6-1b：第三层脚本「执行不进 context」（轴①，兑现 C4-2 接口 2）
   - C6-1c：描述层检索「第二层渐进披露」（轴②，兑现 C4-2 Finding 3 / 接口 3）

## 核心机制（讲解）：四根编排轴

Context 编排 = 在有限预算（context window，前缀稳定可缓存 / 后缀变动）里回答四个问题，每根轴机制不同：

| 轴 | 实测 | 机制 | 损不损 |
|---|---|---|---|
| ① 什么进 | C6-1b 第三层脚本 | **闸门**（in/out，O(L)→O(1)） | 无损 |
| ② 何时进 / 装哪些 | C6-1c 描述层检索 | **取舍**（top-k，O(N)→O(k)） | 有损（recall） |
| ③ 进多少 / 怎么压 | C3 / C4-2 / C5-2 | **旋钮**（体量比，更缓线性） | 无损 |
| ④ 前缀 or 后缀布局 | C6-1a cache | **布局**（稳定前缀复用，命中率=前缀:总长比） | 无损 |

三处压缩同形（轴③）：省幅都 = 压缩后÷压缩前体量比，都不是 O(1) 而是"更缓的线性"——每多一个单位仍累加一条，渐进披露/隔离只把累加的那条压瘦、斜率变缓，不存在"压了就不涨"。

```mermaid
flowchart TB
    Q["任务：要回答什么"] --> AX

    subgraph AX["Context 编排 · 四根决策轴"]
        direction TB
        A1["① 什么进（闸门 in/out）<br/>C6-1b 第三层脚本"]
        A2["② 何时进 / 装哪些（取舍 top-k）<br/>C6-1c 描述层检索"]
        A3["③ 进多少 / 怎么压（旋钮 体量比）<br/>C3 / C4-2 / C5-2"]
        A4["④ 前缀 or 后缀（布局 cache）<br/>C6-1a 前缀稳定性"]
        A1 --> A2 --> A3 --> A4
    end

    AX --> CW

    subgraph CW["Context Window（有限预算）"]
        direction LR
        PRE["前缀区<br/>稳定 · 可 KV-cache"]
        SUF["后缀区<br/>变动 · 每次不同"]
    end

    A3 -. 体量比律 .-> R["省幅/命中率 = 体量比<br/>更缓的线性，非 O(1)"]
    A4 -. 体量比律 .-> R
    A2 -. 唯一有损 .-> L["取舍带 recall 风险<br/>需额外配召回度量"]
```

## 结果（Findings）

### C6-1a · 前缀稳定性 → cache（轴④）

实测（STABLE = 现行 build_worker 布局，人设进前缀 / task 进后缀；JITTER = task 顶进前缀，反模式）：

```
ARM      | call-1 cold | call-2+ warm           | 字段
STABLE   | cache_read=0| cache_read=384, ~79%   | usage_metadata.input_token_details
JITTER   | 0           | 0, 0%                  | response_metadata={} (vendor 字段缺)
input_tokens ≈ 480–486
```

- **F1**：warm 四次 `cache_read` 全钉 384、不随 task 变 → 被缓存的就是 task-无关前缀（人设+工具定义），miss 的是变动 task 后缀。384 = 6×64，踩 DeepSeek 64-token 缓存块；cost/计数信号任何尺度确定可见（C3）。
- **F2（接框架·体量比第四现身）**：hit_rate 79% 的天花板 = 前缀÷总长。推论：前缀越肥/task 越瘦越逼近 1。同 C4-2/C5-2 体量比律，但攻的是 C3"花多少"（重处理多便宜）不是"装多少"（窗口占用）。
- **F3**：JITTER 负对照把命中率从 79% 砸到 0%（人设文本两臂逐字相同，只动位置）→ **可缓存性是布局属性，不是内容属性**。
- **F4（修正 C5-2）**：build_worker 本就把 SYS 当 system 置顶（= STABLE 布局）→ C5-2 的 0.74 **不是布局 bug，是冷尾未被足够复用摊薄**。修法**必要不充分**：布局对 + 前缀过缓存块门槛 + 同 worker 复用够，三者齐了 0.74 才升得动。
- **F5（坑）**：worker 真实路径（`streaming=True` 的 `bind_tools().ainvoke()`）上 `cache_read` 只在 `usage_metadata`，`response_metadata={}`、vendor `prompt_cache_hit_tokens` 全 None。坑 12/14 在之前没验过的 worker 路径上确认——给 worker 做 cache 仪表读 usage_metadata、别碰 vendor。**待补进 CLAUDE.md 踩坑索引。**

### C6-1b · 第三层脚本「执行不进 context」（轴①）

实测（同一数字数任务，唯一变量 = 字数在 context 内算 IN 还是脚本外算 OUT）：

```
L(repeat) | 真字数 | IN footprint | OUT footprint | IN 数得对?
3         | 75    | 108          | 70            | ✗(数成83)
15        | 375   | 276          | 70            | ✗(数成67)
60        | 1500  | 906          | 70            | ✗(数成97)
IN 斜率 ≈ 14 tok/repeat (O(L))   OUT 斜率 ≈ 0 (平 O(1))
```

- **F1**：OUT 70 死平、IN 14 tok/repeat 死线性（两段斜率都恰 14）→ **第三层脚本让 footprint 与处理的数据量解耦（O(L)→O(1)）**，这是"单 skill 携带 context 实际无界"的本体。L=60 时 OUT 瘦 13×。
- **F2（接框架）**：轴①是**闸门**（数据进/不进窗口），轴③是**旋钮**（压多少）——机制不同，IN footprint 下界 = 数据本身、没有压缩可言。
- **F3（修正预测 + 升级 C4-2 F6）**：模型不是"短档准、长档漂"——75 字就数成 83；三次输出（83/67/97）全挤在 60–100、**完全不跟真值（75/375/1500）走**。它没在数，只是吐个看着合理的小数字。**对计数这类操作，模型是 confabulate 不是有偏估计**；能力限是硬"做不了"，不是软天花板优雅退化。长档偏差（差 308/1403）远超采样噪声，结构性。
- **F4**：footprint（O(1) vs O(L)）和正确性（脚本精确 vs 模型 confabulate）双赢同向叠加 → **该进脚本的边界 = 确定性 + 数据重**，数字数正落此格。真实 skill（DOCX-JS、Hermes skill_view）皆此理：脚本不只省 context，是把那步做对的唯一可靠途径。

### C6-1c · 描述层检索「第二层渐进披露」（轴②）

实测（query + ground-truth=note-digest 固定，只变 N；top_k=3；库=3 真 skill + 3 近义副本 + far filler）：

```
   N | ALL fp | RETRIEVE fp | GT 排名 | top-3 召回?
   3 |   170  |   170       |   1     |   ✓        (N≤k，检索 no-op)
   6 |   264  |   125       |   4     |   ✗漏      (近义副本一进就翻转)
  10 |   333  |   125       |   4     |   ✗漏
  30 |   710  |   125       |   4     |   ✗漏
 100 |  2058  |   125       |   4     |   ✗漏      (ALL 比 RETRIEVE 胖 16.5×)
ALL 斜率 ≈ 19.46 tok/skill (O(N))   RETRIEVE 从 N=6 起纯平 125 (O(k))
recall@k 旋钮(N=100, GT 排第4): @1:✗ @3:✗ @5:✓ @10:✓
```

- **F1（头条·新维度）**：召回**有损且失了无法挽回**——卡没进 top-k，模型再会路由也选无可选。**recall 是端到端路由命中的天花板**（C4-2 路由 4/4 是在"卡都在"前提测的，第二层渐进披露打破该前提）。这是上轮"执行不进 context"讨论里"投影有损/静默失败"在描述层的化身：丢的是对的选项、且丢得无声。
- **三探针有损性谱系**：C6-1a cache 无损 / C6-1b 脚本无损 / **C6-1c 检索有损**。Context 节流分两类——压缩动体量（无损）、检索/投影动取舍（有损带 recall 风险）。
- **F2**：keyword 失败根因 = **表面词 ≠ 意图**，分不清规范 skill 和它的近义副本（副本 echo 了 query 原句、表面词命中更高）。这把真实产品答案从"他们这么做"升级成"为什么不得不"：Anthropic 策划活跃集、Hermes 紧凑索引+分类、业界 embedding（语义匹配）——keyword 是地板，embedding/策划是因为地板有 recall 风险才上的。
- **F3**：k 是 footprint↔召回的旋钮（@3 漏、@5 回），但**最优 k 不可先验知**（取决于规范 skill 被多少近义副本压着）。根治：换检索质量（embedding）或治库（去近重复/标规范），单旋钮 k 只治标。

## 认知修正 / 沉淀

1. **"O(1) 省心"是浪漫想象（三探针各兑现一次）**：cache 不是布局对了就高（要过门槛+复用，C6-1a F4）；脚本 footprint 确实 O(1)，但代价是关掉模型可观测性（上轮讨论）；检索 footprint O(k)，但代价是 recall（C6-1c）。每种节流都有它的代价同源。
2. **C5-2 的 0.74 是冷尾不是布局 bug**（C6-1a F4）——纠正了把 Finding 4 读成"agent_multi 布局写错"的隐含理解。
3. **模型对计数是 confabulate 非估计**（C6-1b F3 升级 C4-2 F6）——能力限是硬"做不了"。
4. **框架沉淀**：四轴四机制（闸门/取舍/旋钮/布局）+ 体量比律（轴③④共享）+ 节流无损/有损二分。这是 Context Engineering 工程层可对外讲的骨架。

## 局限 / 交接

1. **任务套缺陷继续（贯穿 C4-1/C4-2/C5）**：footprint/cache 都是 cost 信号、任何尺度确定可见，故都量出来了；但**质量侧**（隔离污染对答案、检索召回对最终回答质量）在玩具上仍 null。C6-1c 的近义副本是合成的（虽建模了真实"多作者近重复描述"）。
2. **三探针都 bypass agent loop 量单变量**——端到端（loop 里真实 cache/footprint/recall 综合表现）未测。
3. **C6-1a 微延伸未做**：前缀加长验 hit_rate 随前缀:总长比上爬（由 F1 可推，跑只是坐成曲线）。
4. **C6-1c embedding 检索未做**：keyword 是地板，embedding 把 note-digest 拉回前列留可选加深。

## C6 进度

- [x] **C6-1 · Context**（本节，三探针 1a/1b/1c + 四轴收口）。工程层系统化完成。
- [ ] **C6-2 · Prompt**：措辞 A/B（同任务两写法→行为差）+ 排列顺序（=C3 欠到 C6 的 context rot / 位置偏置兑现）。可能拆 C6-2a/b。
- [ ] **C6-3 · Harness**：正名 + harness 全景地图，回扣三认知主线（框架 vs LLM 进化 4 次 / agent=管理智能 / production 80% 在基础设施），收尾 + 衔接开源作品（阶段二）。

## 下一步

C6-2（Prompt Engineering 系统化）。

## 相关文件

- [[CLAUDE]] — 项目档案 + 第五阶段规划（C6-1 收口后待更新：踩坑索引补 C6-1a F5）
- [[session-25-isolation-probe-topology]] — C5 收口，C6-1a 续 C5-2 Finding 4 cache 修法
- [[session-23-skills]] — C4-2，C6-1b/1c 兑现其接口 2/3 + Finding 3
- `code/langgraph-poc/probe_prefix_cache.py` — C6-1a 产出（前缀稳定性 cache）
- `code/langgraph-poc/probe_third_layer.py` — C6-1b 产出（执行不进 context）
- `code/langgraph-poc/probe_desc_retrieval.py` — C6-1c 产出（描述层检索）
- `code/langgraph-poc/agent_multi.py` — C5-1，C6-1a 复用其 searcher 前缀
- `code/langgraph-poc/probe_cache.py` / `probe_cache_latency.py` — C3 探针骨架，C6-1a 复用其量法（坑 12/14）
