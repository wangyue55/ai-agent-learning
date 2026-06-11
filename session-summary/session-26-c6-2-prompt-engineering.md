---
date: 2026-06-04
type: retrospective
tags: [Agent, AI, PromptEngineering, ContextEngineering, ContextRot, ToolUse, Saturation, ScaleLaw, LangGraph, DeepSeek]
project: ai-agent-learning
status: active
---

# Session 26 · C6-2 · Prompt Engineering 系统化（措辞杠杆 + context rot + 业界对照）

C6 第二块。Prompt Engineering 管"喂给 model 的文字本身怎么写"。本节用两个探针量两条基本问题——措辞强度有没有行为杠杆、排列顺序影不影响行为（= C3 欠到 C6 的 context rot），并附 Context Engineering 业界四动词对照，把 C6-1 四轴接进通用框架。

**结论先行**：C6-2 三个探针**全饱和**（措辞 v1/v2、context rot v1），合起来钉出一条诚实的**尺度/不确定性门槛律**——Prompt Engineering 的经典效应（措辞杠杆、位置偏置）在知识管理 agent 的玩具尺度 + 良调模型（deepseek-chat）上**不咬**：措辞杠杆要真实决策不确定性才显、位置偏置要够长 context 才咬。三个饱和不是探针失败，是把效应的**触发阈值**标了出来——知道效应何时不咬，和知道它何时咬同样值钱。这也是贯穿 C4-1/C4-2/C5/C6-1 的"任务套缺陷"又一次现身，外加 senior 教训：**别假设某效应在你的尺度上咬，要量**。

## 本节目标

1. **措辞 A/B**：同任务、同内容，只改 system prompt 措辞强度，行为变不变。
2. **排列顺序**：同内容换位置，行为变不变（兑现 C3 欠的 context rot / lost-in-the-middle）。
3. **（讨论）** 把 C6-1 四轴对照业界"通常说的 context engineering"，形成对外可讲的统一认知。

## 结果（Findings）

### C6-2a · 措辞 A/B（v1 + v2 合并定论）

单一变量 = system prompt 对"用不用工具/先核实"的措辞强度，三点梯度 NONE / MAY（可以）/ MUST（必须+禁令）。

```
v1（任务=数字数,bind count_words；turn-1 调工具 or 自答）:
  NONE 10/10  MAY 10/10  MUST 10/10  (全 100% 调工具,零 confabulate)
v2（headroom 版:问「设计模式23种」这篇不存在但强先验的笔记,bind list/read）:
  NONE 10/10  MAY 10/10  MUST 10/10  (仍全 100% 调工具核实,零背模式)
```

- **F1**：两版全饱和。v1 因任务被 affordance 锁死（count_words 动词直接匹配"数字数"），措辞无余地；v2 故意制造自答诱惑（GoF 烂熟于心、问一篇不存在的笔记），**连强先验诱惑都没能让 deepseek 跳过核实**。
- **合并定论**：**deepseek-chat 的 tool-use discipline 对措辞强度完全鲁棒**——NONE→MUST 在"是否调工具/先核实"这个决策上零杠杆。
- **原则（给 C6-2 原则集）**：**措辞的行为杠杆 ∝ 模型在该决策上的不确定性**。tool-use 决策 deepseek 不确定性≈0 故杠杆≈0；真实杠杆在**输出怎么成形**（格式/结构/约定，note-digest house style 那类有真实变异空间的地方）。
- **模型相关备注**：这是 deepseek-chat 的 tuning 性质，弱模型可能显梯度，不是普适律。

### C6-2b · 排列顺序 → context rot（位置偏置）

兑现 C3 欠的 context rot。单一变量 = needle（随机验证码，先验猜不到）在长 filler 中的位置。

```
filler 200 行(~6K token),needle 位置 0/25/50/75/100%:
  全部 10/10 = 100% 召回,无 U 形。
```

- **F1（备选支命中）**：200 行（~6K token）context 还**不够长**、位置没咬。单一独特 needle 在几 K token 里对 deepseek 太好找，无论埋哪都召回。
- **尺度律**：lost-in-the-middle 要到几十 K token、中段足够深才显形，同 C3"要够大 prefill 才超噪声地板"——这里是"**要够长 context 才让位置咬**"。**长 context 版（FILLER_LINES≈1000/~30K token）未做**，留延伸闭 C3 欠条。
- **与 C6-1a 配对**：位置的 **cache 效应**（轴④，C6-1a 已量出 79% 命中）+ 位置的**行为效应**（context rot，本节玩具尺度下 null）——同一个"排列顺序"被 cache 和 behavior 两条轴各切一刀。

### Meta 发现 · 三连饱和的尺度/不确定性门槛律

C6-2 三连饱和（措辞 v1、措辞 v2、rot v1）合起来是一条发现：**Prompt Engineering 的经典效应在玩具尺度 + 良调模型上不咬**——措辞杠杆需要真实决策不确定性、位置偏置需要够长 context。诚实价值：三个饱和把"效应的触发阈值"标了出来。这是"任务套缺陷"（dataset/尺度太小让效应不显形）第 N 次现身，也是 senior 本能：先量再断言。

## 附：Context Engineering 业界对照（把 C6-1 四轴接进通用框架）

> 本节整合一次外部调研，situate C6-1 自推的四轴。来源见文末参考。

**WHY（三条架构硬约束）**：业界共识——context engineering 的根子在有限注意力、位置偏置、无状态（ByteByteGo）。一句被反复引用：当模型够强时，多数失败不再是智能失败、而是 context 失败（本可答对却没拿到需要的、或拿了太多不需要的）。

**WHAT（主流四动词，LangChain）**：
- **Write**（写出去）：上下文存窗口外（scratchpad/memory），需要时再取。
- **Select**（选进来）：相关的拉进窗口（RAG、记忆检索、工具/skill 选择）。
- **Compress**（压）：保信息缩体量。实证：observation masking 比 LLM 摘要更省更稳、两者都省 50%+（JetBrains）；Claude Code 超 95% 窗口 auto-compact、Cognition 在 agent-agent 交接处摘要（LangChain）。
- **Isolate**（隔离）：上下文分多 agent/沙盒互不污染。

**失败模式（要防）**：context poisoning（幻觉进上下文）、distraction（上下文压过训练先验）、confusion（无关上下文影响输出），外加 clash（冲突）、rot（长了退化/位置偏置）。

**四轴 ⊗ 四动词映射**：

| C6-1 轴（决策维度） | 业界动词 | 我们的实测 |
|---|---|---|
| ① 什么进（闸门 in/out） | Write | C6-1b 第三层脚本 |
| ② 何时进/装哪些（取舍） | Select | C6-1c 描述层检索 |
| ③ 进多少/怎么压（旋钮） | Compress | C3 / C4-2 / C5-2 |
| ④ 前后缀布局（物理布局） | （四动词没单列） | C6-1a cache + C6-2b rot |
| （多 agent，C5） | Isolate | C5 真隔离 |

两个观察：
1. 业界把 **Isolate 算进 context engineering**，我们放在多 agent（C5）——其实跨界（隔离既是 context 手段也是拓扑手段，C5-2 正交表已埋）。
2. 我们的**轴④（物理布局：前缀/后缀、cache、位置）四动词没单独立项**，散在"KV-cache 优化"和"位置偏置"两处。但它是一等杠杆，我们两面都量了（cache 成本面 1a / 位置行为面 rot 2b）——这是我们框架比四动词多出来的一刀，对 Harness 岗最值钱（cache 命中率直接是钱）。

**如何构建"全面"的 context（先纠这个词）**：**"全面" ≠ 把所有相关的都塞进去**。这门学科存在恰恰因为多了会伤（成本 + rot + distraction + confusion）——拿了太多不需要的本身就是 context 失败。"全面"应读成**充分而不臃肿：该有的不缺、不该有的不留、摆对位置、按步现装**。

每次 LLM 调用的决策（四动词 ⊗ 四轴）：(1) 这一步真正需要啥（Select/轴①②）；(2) 常驻还是 JIT 取（Anthropic 渐进披露 + note-taking 持久化，代价是 runtime 探索比预取慢 = round-trip 代价）；(3) 老的/重的压不压（Compress/轴③）；(4) 能恢复但不必常驻的写出去（Write）；(5) 要不要拆干净窗口的子任务（Isolate/C5）；(6) 摆哪儿（稳定的进可缓存前缀、重要的别埋中段，轴④）。

**再退一步 = workflow engineering（LlamaIndex）**：先问需要哪串 LLM 调用 + 非 LLM 步骤，把能确定性做的交给确定性逻辑/工具，而非全塞进一次 LLM 调用。接 C6-1b"确定性甩进脚本" + S14"先质疑需不需要 agent"——**有时构建好 context 的最佳动作，是让那一步根本不进 LLM**。

## 认知修正 / 沉淀

1. **修正"强措辞→行为变"的朴素直觉**：措辞行为杠杆不是普适的，是 ∝ 模型在该决策上的不确定性；良调模型在确定的决策（tool-use）上对措辞免疫。
2. **沉淀·效应有触发阈值**：措辞杠杆有不确定性门槛、位置偏置有 context 长度门槛——别假设效应在你的尺度上咬，要量（三连饱和把阈值标了出来）。
3. **沉淀·框架定位**：C6-1 四轴 ⊆ 业界 context engineering 同一学科，且多出"物理布局"一刀；Isolate 跨 Context/拓扑两界。

## 局限 / 交接

1. **context rot 长 context 版未做**（C6-2b-v2，FILLER_LINES≈1000/~30K token）——留延伸，正经闭 C3 欠条、把 U 形逼出来。
2. **措辞杠杆的"正样本"未测**：要看见措辞杠杆，下一步应换测**格式/约定遵守**（note-digest house style 那类有变异空间的行为），而非已饱和的 tool-use。
3. **单模型**：全 deepseek-chat；跨模型（弱模型可能显梯度）未测。
4. **都 bypass loop 量单前向/单变量**；端到端综合行为未测。

## C6 进度

- [x] **C6-1 · Context**（session-26 前半，三探针 1a/1b/1c + 四轴收口）
- [x] **C6-2 · Prompt**（本节，措辞合并定论 + rot 尺度律 + 业界四动词对照）
- [ ] **C6-3 · Harness**：正名 + harness 全景地图，回扣三认知主线（框架 vs LLM 进化 4 次 / agent=管理智能 / production 80% 在基础设施），收尾 + 衔接开源作品（阶段二）。

## 下一步

C6-3（Harness Engineering 系统化），收尾阶段一。

## 相关文件

- [[CLAUDE]] — 项目档案（C6-1 收口后待更新：踩坑索引补 C6-1a F5）
- [[session-26-c6-1-context-engineering]] — C6-1，本节四轴对照的来源框架
- [[session-23-skills]] — C4-2，note-digest house style（措辞"正样本"候选）
- `code/langgraph-poc/probe_wording.py` — C6-2a v1（措辞 A/B，数字数任务，饱和）
- `code/langgraph-poc/probe_wording_v2.py` — C6-2a v2（headroom 版，强先验不存在笔记，饱和）
- `code/langgraph-poc/probe_context_rot.py` — C6-2b（context rot，200 行短 context 下 null）

### 业界参考（Context Engineering 对照）

- LangChain — Context Engineering for Agents（write/select/compress/isolate；失败模式；auto-compact/Cognition）：https://www.langchain.com/blog/context-engineering-for-agents
- Anthropic — Effective context engineering for AI agents（渐进披露 + note-taking + JIT vs 预取）：https://www.anthropic.com/engineering/effective-context-engineering-for-ai-agents
- ByteByteGo — A Guide to Context Engineering for LLMs（三条架构约束；context 失败而非智能失败）：https://blog.bytebytego.com/p/a-guide-to-context-engineering-for
- JetBrains Research — Efficient Context Management（observation masking > LLM summarization，省 50%+）：https://blog.jetbrains.com/research/2025/12/efficient-context-management/
- LlamaIndex — Context Engineering Guide（workflow engineering：确定性步骤 vs LLM 步骤）：https://www.llamaindex.ai/blog/context-engineering-what-it-is-and-techniques-to-consider
