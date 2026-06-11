---
date: 2026-05-28
type: retrospective
tags: [Agent, AI, Eval, DeepSeek, LangGraph]
project: ai-agent-learning
status: active
---

# Session 16 · C1-2 · regression diff + 噪声地板

第五阶段第二节。闭合 "eval 闭环" 的那个 **环**——回归对比工具,并在用它之前先建立**噪声地板**作为解读基准。

## 本节目标

1. 建 regression diff 工具,闭合 "改 → 重跑 → diff → 退化了没" 的回路。
2. 前置认知:建立**噪声地板**——零改动重跑能飘多少,作为解读一切 diff 的基准线。
3. 范围修正:把原本预告的 C1-2 拆成 **C1-2(diff + 噪声地板)+ C1-3(LLM-judge)**。本节只做前者。第二份 baseline 用零改动重跑(不碰 agent,零 C6 渗透)。

## C1-2 为什么是 diff + 噪声地板(而不只是 diff)

"eval **闭环**" 字面就是这个回路。但 LLM 输出非确定性——**两次一模一样的运行,baseline 不会一样**。读 diff 之前必须先知道"零改动重跑能飘多少",否则无法区分**信号**与**噪声**:一个 verdict 从 pass 变 fail,可能是真退化,也可能只是抖动。

Java 类比:这不像 JUnit(确定性,diff 干脆),更像**性能基准测试**——得先跑 N 次拿到方差带(variance band),才能判断一次变慢是真 regression 还是噪声。

## 核心概念

### 1. eval 闭环的"环" = regression loop

LLM-judge 是给*打分质量*加料,跟环本身正交;diff 工具才是闭合回路的那一笔。所以 regression 先做。

### 2. 噪声地板 = test-retest 可靠性

传统确定性测试没这个问题;LLM eval 有。**噪声地板是 LLM eval 区别于传统测试的根本点之一。**

### 3. 两层 diff

| 层 | 含义 | 严重度 |
|---|---|---|
| **verdict 迁移** | 结论变了(pass↔fail) | 高——结论级 |
| **行为漂移** | verdict 不变, 但 trajectory / 步数变了 | 低——路径级噪声 |

diff 工具**只客观呈现两层、不自动判"退化"**——判定线要等噪声地板数据出来才画得准。先不写阈值逻辑(抵制功能蔓延)。

## 关键代码:compare_baselines.py

```
load 两份 baseline.json
   ↓
group_by_task(task_id)
   ↓
per task: verdict 多重集 / pass 率 / 步数列表 / distinct trajectory 集合
   ↓
分流: verdict 迁移 / 行为漂移(verdict 稳) / 完全稳定 / 增删
   ↓
打印 + 噪声地板读数 footer
```

设计守三条:**repeat 任务比 pass 率不比 run_index**(两份里的 run 0 不是"同一个东西",都是采样);**verdict 用多重集比较**(兼容 manual);**dataset 变了单列 added/removed**。

## 结果与发现

噪声地板(零改动重跑 diff,两份各 16 runs):

```
verdict 翻转: 0 个
纯行为漂移:   2 个   (T2-02, T4-02)
完全稳定:     12 个
```

### Finding(明星)· T2-02 当场抓到 defensive-search 在翻硬币

```
[T2-02] verdict=pass 稳定
  read_note>count_words  →  search_notes>read_note>count_words
  steps: [3] → [4]
```

同任务、同输入、两次跑出两条路径。**session-15 Finding 2 升级**:defensive-search 不是"某些任务搜某些不搜",是**模型在单任务内部随机决定要不要先搜一遍**。从"跨任务不一致"变成"任务内随机",数据钉死。

### Finding · T5-02 跨两次稳定 fail

T5-02(通识问题跳工具)没进漂移列表,两次都 fail / 0 工具。出现一个二分:

- **"完全跳过工具"(T5-02)→ 跨两次稳定**
- **"冗余多调一个工具"(T2-02 的 search)→ 随机**

epistemic 克制:T5-02 只有 2 样本,**"稳定" ≠ "确定性"**,坐实要 repeat:5。

### 噪声地板对后续的 3 条操作含义

1. **verdict regression 可靠**:地板 0,未来任何 verdict 翻转都是**信号**。diff 工具能放心用。
2. **subset 断言(坑 1)被验证为噪声鲁棒**:`tools_expected` 当初定成"子集断言、允许额外调用",正因如此 T2-02 多调的 `search_notes` 没被判 fail。若当初做成精确集合断言,T2-02 会在 search 噪声上反复翻 pass/fail。
3. **步数自带噪声带**:单任务纯靠非确定性就能飘 ±1 步(3↔4)。效率退化要 3→7 这种量级 + repeat 才算信号。

## 踩坑记录

### 坑 5 · 日期文件名重跑会覆盖

- **现象**:`run_eval.py` 输出 `baseline-YYYY-MM-DD.json`,当天零改动重跑会**覆盖同名文件**,第二份 baseline 拿不到。
- **根因**:文件名粒度只到日期,不足以区分同一天的多次运行。
- **解决**:重跑前 `cp` 一份存为 `noise-run1.json`;`compare_baselines.py` 吃两个显式路径参数,不依赖固定文件名。
- **教训**:任何"要保留历史版本"的产物,**文件名粒度必须细到能区分两次产生**(日期不够,要到 run 序号或时间戳)。本节没改 runner(抵制蔓延),用 cp 绕过;真要常态化对比,runner 命名应升级。

### 坑 6(轻)· 脚本放哪由它 import 什么决定

- **现象**:`compare_baselines.py` 只 `import json`,无 agent 依赖 → 放 `eval/` 子目录干净。
- **对照坑 4**:`run_eval.py` 因为 `from common import` 必须在根目录。
- **教训**:**脚本的物理位置由它的 import 依赖决定,不由"整齐感"决定。** 纯数据处理脚本无依赖,放哪都行;import 项目模块的脚本受 Python import 解析约束。

## 认知修正

### 修正 1 · defensive-search:跨任务不一致 → 任务内随机

session-15 只能说"T2-02 没搜而别的搜了,不稳定"。本节用同任务两次跑出两条路径的硬数据,把它升级为"模型在单任务内部随机决定"。

### 修正 2 · 读 regression 之前必须先有噪声地板

这是 LLM eval 区别于传统确定性测试的根本点。没有噪声地板,一个 pass→fail 无法判断是退化还是抖动。**先量噪声,再读信号。**

### 修正 3 · verdict 层 repeat=1 经验上够用

session-15 给 T2-01 跑 3 次是好直觉,但噪声地板显示 verdict 层 0 翻转——**对 verdict 而言 repeat 非必需**。需要 repeat 的是 trajectory / efficiency 层。

## eval 本身没告诉我什么(局限)

1. **样本小**。多数任务 1-2 次,"稳定" ≠ "确定性"。T5-02 要 repeat:5 才能称稳。
2. **没 diff final_answer**。只比了 verdict / trajectory / steps。manual 任务的**答案内容**变化没捕捉——那是 C1-3 LLM-judge 的活。
3. **T2-01(6/6 search)vs T2-02(翻)的概率差异未解释**。N 太小,不编理论。
4. **噪声地板只测了 1 对 baseline**。严格说该多测几对取分布,才算真正的方差带。

## 下一步预告:C1-3 LLM-as-judge

- 给 manual 任务(T3-03 / T4-02)加 `judge_rubric` 字段
- `judge_eval.py`:后处理 baseline,对 `verdict=manual_review` 的 run 调 DeepSeek(temp=0)判分,附 `{verdict, reason}`,写 judged baseline
- **关键 · judge 验证**:用 good / bad 固定样本测 judge 是否**真能区分**——一个只会盖章 pass 的 judge 是无用的
- 已知局限:judge 自身是 LLM 也有噪声(temp=0 压制);self-judging(judge 与 agent 同模型)是结构性盲点

完成后 C1 模块整体收官,进 C2(MCP 实操)。

## 相关文件

- [[CLAUDE]] — 项目档案 + 第五阶段规划
- [[session-15-eval-loop]] — 上一节,C1-1(dataset + runner + baseline)
- `code/langgraph-poc/eval/compare_baselines.py` — 本节产出
- `code/langgraph-poc/eval/results/noise-run1.json` + `baseline-2026-05-28.json` — 噪声地板对比的两份 baseline
- [[session-17-llm-judge]]
