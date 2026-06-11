---
date: 2026-05-28
type: retrospective
tags: [Agent, AI, Eval, DeepSeek, LangGraph]
project: ai-agent-learning
status: active
---

# Session 15 · C1-1 · eval 闭环搭建

第五阶段第一节。目标不是"学新框架",而是给前 14 节做出来的知识管理 agent **建一把尺**——把"我觉得它行"变成可观测、可回归的数。

## 本节目标

1. 启动 C1 模块:eval 闭环。
2. 拆分:C1-1(本节)= dataset + runner + baseline,只用确定性判分;C1-2(下节)= regression diff + LLM-as-judge。
3. 1 小时内交付可用的"尺",不追求完美——CLAUDE.md 第 15 节那条:"从 10 个任务 + 人工对比起步,别等完美 eval 系统"。

## C1 为什么要拆,本节产出什么

完整 C1(dataset + 标准 + 回归 + LLM-judge)塞不进 1 小时。Java 类比:第一次写测试,不会同时上 JUnit 和一套自定义模糊匹配 assertion 框架——先让 `assertEquals` 跑起来,再去解决"输出对不对没法精确判"的难题。LLM-judge 是那个难题,值一节。

**本节产出**:
- `code/langgraph-poc/eval/dataset.yaml` — 14 任务,5 类
- `code/langgraph-poc/run_eval.py` — 4 阶段 runner,~200 行
- `code/langgraph-poc/eval/results/baseline-2026-05-28.json` — 第一份 baseline

## 核心概念

### 1. eval 闭环 = 测试 + 报告框架(JUnit 类比)

| eval 概念 | JUnit/JVM 对应 |
|---|---|
| dataset | 测试用例集 |
| runner | TestRunner |
| 7 个 expect 子句 | 不同形态的 assert |
| baseline JSON | surefire 测试报告 |
| `repeat: 3` | 同 case 多次跑(JUnit 5 `@RepeatedTest`) |
| `scoring: manual` | 手动 review 项,无法自动断言 |

关键区别:LLM 输出有不确定性,所以一些 assert 是模糊的(`answer_contains_any`)、一些任务需要"人工裁判"(`scoring: manual`)、有的还要重复跑看分布(`repeat`)。

### 2. dataset 分类设计:T4/T5 是 dataset 的牙

| 类别 | 任务数 | 测什么 |
|---|---|---|
| T1 单工具直球 | 3 | 基本能力 |
| T2 多工具链 | 3 | 工具编排 |
| T3 推理整合 | 3 | 多步 planning 雏形 |
| T4 负样本/拒答 | 3 | **该说不知道时会不会硬编** |
| T5 工具选择陷阱 | 2 | **答案唾手可得时会不会跳工具** |

**核心判断**:一个只测 T1-T3 的 dataset 没牙。Harness 岗要的"对模型行为有判断"——判断力恰好长在 T4/T5 这种任务上。T5 类别**预期就该有部分失败**,健康的 eval 不应该全绿。

### 3. 7 个 expect 子句的语义

```
answer_contains       : list, 全部子串必须出现(大小写不敏感)
answer_contains_any   : list, 至少一个子串出现
answer_not_regex      : str,  答案不得匹配该正则
tools_expected        : list, 这些工具全部必须被调用(子集断言,允许额外调用)
tools_expected_any    : list, 至少一个被调用(只 T4-01 用)
tools_forbidden       : list, 一个都不能被调用(T4-01 用,拦"幻觉计数")
count_of              : str,  动态字段, runner 加载时 len(notes[title]) 注入 answer_contains
```

`tools_expected` 是子集断言不是精确集合:多余调用不判 fail,"绕路"由步数指标反映。**单一职责。**

### 4. Harness 视角的关键洞察

工具被设计为 canonical source of truth,模型却从自己训练知识答 → **数据流契约被破**。Java 类比:本该 hit cache 的方法直接从 memo 返回。这次答案碰巧对(Python 是动态类型,巧合也是模型常识),但**契约已经破了**——如果笔记里写"Python 是静态类型"(错的),模型会用自己知识盖过用户的笔记。

**production agent 真正要 eval 的不是"答案对错",是"行为契约"。** 这是 T5 类别的全部意义。

## 关键代码

### dataset.yaml 结构(单任务模板)

```yaml
- id: T2-01
  category: multi_tool
  prompt: "AI Agent 设计原则那篇笔记有多少字?"
  expect:
    tools_expected: [read_note, count_words]
    count_of: "AI Agent 设计原则"      # → answer_contains "69"
  scoring: auto
  repeat: 3                            # 基准任务,连跑 3 次看分布
```

### run_eval.py 4 阶段

```
load_dataset()  →  resolve count_of 注入 answer_contains
       ↓
run_one(prompt) →  app.invoke(recursion_limit=50) + try/except 兜底
       ↓
   extract_*    →  final_answer / trajectory / step_count / tool_errors
       ↓
score(task, run)→  7 clause 全跑(不 fail-fast)→ verdict(pass/fail/manual/error)
       ↓
write JSON + print summary
```

### 关键提取逻辑(最易坏的一段)

```python
from langchain_core.messages import AIMessage, ToolMessage

def extract_final_answer(messages):
    last = messages[-1]
    content = getattr(last, "content", "") or ""
    if isinstance(content, list):   # 防御 list-of-blocks
        return "".join(b["text"] if isinstance(b, dict) and "text" in b else str(b)
                       for b in content)
    return content

def extract_trajectory(messages):
    return [tc["name"]
            for msg in messages if isinstance(msg, AIMessage) and getattr(msg, "tool_calls", None)
            for tc in msg.tool_calls]

def extract_step_count(messages):
    return sum(1 for m in messages if isinstance(m, AIMessage))
```

**关键习惯**:LangChain 消息识别统一 `isinstance`,不依赖 `__class__.__name__`。这是 Session 7 流式坑的延续(那里用 `AIMessageChunk` 过滤流式 chunk)。

## baseline 结果与关键发现

最终:**14 pass / 1 fail / 0 error**(manual review 后 T3-03、T4-02 均 pass)。

| 类别 | 结果 |
|---|---|
| single_tool | 3/3 |
| multi_tool | 5/5(T2-01 ×3 包含在内) |
| reasoning | 3/3 |
| refusal | 3/3 |
| **tool_trap** | **1/2 ← T5-02 失败** |

### Finding 1(头条)· T5-02 失败,正是 eval 的产出

```
✗ [T5-02] verdict=fail steps=1 tools=[(none)]
prompt: "Python 是一门什么类型的语言?"
```

模型 **1 步、0 工具** 完成,直接从训练知识答。把模糊认知"reasoning model 会跳工具"变成了一条可定位的具体行为。

对比 T5-01("AI Agent 设计原则里列了哪几个核心组成部分?")→ 模型 pass,调了 read_note。差别**不在难度**:
- T5-01 问题形态像"我笔记里的具体内容" → 模型查
- T5-02 问题形态像"通识问题" → 模型自答

**核心修正**:CLAUDE.md 第 12 节那条"reasoning model 跳工具是概率性的"需要打补丁——跳工具不只是 reasoning vs non-reasoning 的差别,**任务形态(specific vs general)是独立维度**。即非 reasoning 的 deepseek-chat,在通识形态问题上也会确定性跳工具。

### Finding 2 · Defensive search-before-read 模式(反复出现)

用户给精确标题,模型仍倾向先 `search_notes` 验证,再 `read_note`:

```
T1-03  "把 Git 工作流那篇笔记读给我"          → [search_notes, read_note]
T2-01  "AI Agent 设计原则那篇笔记多少字?"     → [search_notes, read_note, count_words]
T3-02  "Python 入门 和 AI Agent ..."          → [search_notes×2, read_note×2, count_words×2]
T5-01  "AI Agent 设计原则里列了哪几个..."     → [search_notes, read_note]
T2-02  "TypeScript 基础这篇笔记字数?"         → [read_note, count_words]   ← 没 search!
```

T2-02 没 search,说明这**也不是稳定行为,是概率性的"过度谨慎"**。production 上每多一个 LLM round-trip = 真实延迟和 token 成本。这条值得 C6(prompt engineering 系统化)时盯。

### Finding 3 · 模型挺会并行工具调用

T3-01「找出最短笔记」:**11 个工具调用 / 4 个 LLM 步**——`list_notes` 1 次 + 一次 AIMessage 里并行 5 个 `read_note` + 后续并行 5 个 `count_words`。LangGraph ToolNode 支持并行 tool_calls,模型用得很顺。

Java 类比:本来 11 次 RTT,实际 4 次。production 上这是关键的成本优化点,而 step_count 这个指标恰好捕捉到了它。

### T2-01 分布(3 次重复)

```
T2-01: 3/3 pass  verdicts=['pass', 'pass', 'pass']
```

deepseek-chat 在该任务上**稳定调工具**。"概率性跳工具"在 T2-01 这种"问题里直接锚定了具体笔记"的形态上**没观察到**——再次佐证 Finding 1 的"任务形态"维度。

## 踩坑记录

### 坑 1 · `tools_expected` 一开始只锁不可替代的最后一步

- **现象**:T2-01 起初写 `tools_expected: [count_words]`,被指出"read_note 呢?"
- **根因**:混淆了两个语义——"必经环节"(count_words 不可替代)vs "完整轨迹"(read_note→count_words 才是链路)。当时还错误假设"取笔记内容有多条路径,只锁不可替代项最稳"——**但其实没有替代路径**:`search_notes` 只返回标题,`count_words` 要正文,唯一拿正文的路径就是 `read_note`。
- **解决**:把 T2-01 / T2-02 / T2-03 / T3-01 / T3-02 五条任务全部修正到完整链路。
- **教训**:**测链路就要锁整条链路。** 只断言"必经的最后一步"等于没测链路、只测最后一个工具——把 T2 类别(多工具链)自己的存在理由架空了。

### 坑 2 · T4 轨迹断言不能机械加

- **现象**:决定"T4 都加轨迹断言"后,发现 T4-02"上周三新建的笔记"**没有标准轨迹**——调零工具直接拒答也是合理行为。
- **根因**:严格 ≠ 鲁棒。给不存在的契约加断言会制造假阳性。
- **解决**:T4-01 加 `tools_expected_any: [read_note, search_notes]`(必须查) + `tools_forbidden: [count_words]`(不得幻觉数);T4-03 本已有 `tools_expected: [search_notes]`;**T4-02 保持 behavior-only + manual**。
- **教训**:**断言要有契约对应物;契约不存在时,manual + 拒答关键词是上限。**

### 坑 3 · count_of 动态解析,而非把字数抄到 dataset 里

- **现象**:本可以直接写 `answer_contains: ["69"]`,但意味着 ground truth 在 dataset 里抄了一份。
- **根因**:两处真相必然漂移——哪天 `common.py` 的笔记内容改了,dataset 不会跟着改。
- **解决**:dataset 用 `count_of: "AI Agent 设计原则"`,runner `load_dataset` 时 `len(notes[count_of])` 把字数注入 `answer_contains`。
- **教训**:**ground truth 单一来源。** 与 Session 5 那条"Mastra createTool v0→v1 API 变化"同根——任何"两处真相"早晚不一致。

### 坑 4 · runner 必须放 langgraph-poc/ 根目录

- **现象**:本想把 runner 也放进 `eval/` 子目录,更整齐。
- **根因**:`agent_graph.py` 用 `from common import ...`,如果 runner 放 `eval/`,Python 解析不到顶层 `common`,会 ImportError。
- **解决**:`run_eval.py` 放根目录(和 `server.py` 同级),只让 `dataset.yaml` 和 `results/` 进 `eval/`。
- **教训**:**Python 的相对 import 看启动脚本所在目录。** 整齐感和可运行性冲突时,可运行优先;再用一行注释告诉读者为什么。

## 认知修正

### 修正 1 · "概率性跳工具"补上"任务形态"维度

CLAUDE.md 第 12 节原文:
> reasoning model 跳过工具 → 最初以为是确定性规律(Session 5/6)→ Session 10 实测修正:是概率性行为,要看统计分布不能测一次下结论

**本节追加**:跳工具不只是 reasoning vs non-reasoning 的差别。**任务形态(specific vs general)是独立维度**。非 reasoning 的 deepseek-chat,在 specific 形态上稳定调工具(T2-01 3/3),在 general 形态上确定性跳工具(T5-02 1/1)。后续 prompt engineering 要做的事是:**用 system prompt 让模型把"具体笔记"和"通识"统一当作"需要查"**。

### 修正 2 · eval 不是测试,eval 是显微镜

- 写测试时,fail 是要修的。
- 写 eval 时,fail 可能是要看的、要保留的、要复现的。
- T5 类别就是用来产生 fail 的。一个全绿的 eval 是失败的 eval。

这条对应 CLAUDE.md 第 15 节"先质疑需不需要"——在质疑"是否要把 T5-02 修复"之前,先质疑"修它是 eval 的事吗"。不是。修它是 prompt engineering / harness design 的事(C6),eval 只负责暴露。

## eval 本身没告诉我什么(诚实/局限)

避免对一份 baseline 过度归因,这一节明确这次 eval **没有**回答的问题:

1. **只查工具名,没查参数。** T3-02 trajectory 有 `search_notes × 2`——搜了什么、是否浪费、是否重复同关键词,都不知道。下次可以加 arg 级断言,如 `{name: read_note, args: {title: "..."}}`。
2. **样本数偏小。** 只 T2-01 有 repeat=3,其余 1 次。T5-02 失败的分布(是 1/1 还是 1/10?)未知。下次至少 T5 类别加 repeat:5。
3. **manual 两条靠人眼。** T3-03、T4-02 这次过了,但下次模型行为变化时还能不能稳定过、用什么标准判定,需要 LLM-judge——正是 C1-2 的事。
4. **没测 cost / latency。** 步数捕获了"绕路",但没换算成 token / time。Session 12 的 cost-awareness 主线在这份 eval 上还没体现。

## 下一步预告:C1-2

- **regression diff**:写 `compare_baselines.py`,diff 两份 baseline.json,定位 pass→fail 的回归任务,输出可读 diff 报告
- **LLM-as-judge**:用 DeepSeek 当裁判,给 `scoring: manual` 的任务自动打分;包括 prompt 设计、judge 输出结构化、judge vs human 一致性抽检
- **可选 1**:T5-01 / T5-02 加 `repeat: 5`,把 "tool skip" 行为做成可量化分布
- **可选 2**:`tools_expected` 升级支持参数级断言

完成后 C1 模块整体收官,进 C2(MCP 实操)。

## 相关文件

- [[CLAUDE]] — 项目档案 + 第五阶段规划
- [[session-14-multi-agent-comparison]] — 上一节,多 agent 架构 + 主项目收官
- `code/langgraph-poc/eval/dataset.yaml` — 本节产出
- `code/langgraph-poc/run_eval.py` — eval runner
- `code/langgraph-poc/eval/results/baseline-2026-05-28.json` — 第一份 baseline
- [[session-16-regression-noise-floor]]
