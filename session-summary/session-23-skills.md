---
date: 2026-06-01
type: retrospective
tags: [Agent, AI, Skills, ProgressiveDisclosure, Claude, HermesAgent, ContextEngineering, DeepSeek, Eval]
project: ai-agent-learning
status: active
---

# Session 23 · C4-2 · Skills 作为可迁移的 Context-Engineering 模式(C4 收官)

C4 下半场。Skills 是 Anthropic/Claude Code 的构造,但 DeepSeek 没有原生特性——本节按"**可迁移的 context-engineering 模式、能在任何 harness 上复刻**"来内化它:在 DeepSeek 上自建一套最小渐进披露,用两个探针把机制量到 `usage_metadata` 的数上,再对照两个真实产品(Claude / HermesAgent)的加载机制。

**结论先行**:(1) 渐进披露**不是**把 context 成本压成平的,是把斜率从"每 skill 一个 body"降到"每 skill 一张卡片",省幅由 description:body 体量比定死(本节 ~37%);(2) skill 注入**可靠传递约定**(house style 采纳 0→5),但"模型能不能执行每条子规则"是另一件事;(3) 整套纯用 system prompt 文本 + 一次路由调用在 DeepSeek 上跑通,Skills 是 harness 层模式、非 model 特性——这点真实产品已做成开放标准(agentskills.io),坐实可迁移定位。

## 本节目标

1. 把 Skills 作为可迁移模式理解:与 MCP(C2)、与 Tools 的区分轴。
2. 在 LangGraph/DeepSeek 上自建最小渐进披露,看见三机制点:渐进披露 / Skills≠Tools / 模型自选路由。
3. 数据回扣:token 经济学探针(接 C3"装了多少"轴)+ behavior 探针(接 C1 判分思路)。
4. 对照真实产品(Claude / HermesAgent)的加载机制,把玩具量到的机制和真货逐条对上。

## 核心机制(讲解)

**区分轴(接 C2)**:MCP 扩展"能做什么"(接线协议 + 执行在别处,基本单位是 tool);**Skills 扩展"知道怎么做"**(按需把 know-how 注入 context,模型用自己已有能力执行,基本单位是 procedure)。tool 是你**调用**它(结构化 args、执行在 ToolNode/server);skill 是被**注入**(模型读一段 runbook,自己动手做)。tool = "打电话让别人做 X";skill = "把'怎么做 X'的手册读进工作记忆,自己做"。

三个机制点:
1. **渐进披露**:默认只 description 在 context(便宜、常驻),body 命中才加载(贵、按需)。`description` 字段就是**路由面**。
2. **Skills≠Tools**:skill 是拼进 system prompt 的纯文本,不走 `bind_tools`、不产 tool_call——与 C2 的工具是两条路。
3. **模型自选路由**:模型只看 description 卡片决定加载哪个 body。

**最幸运的一点**:这个环境本身就是真 Skills 系统——它以 `name + description + location` 卡片喂 skill,body 不在 context,相关时才 `view` 那个 location 加载。本对话里已做过两次(写总结前因规范触发去 `view` notebook-management 的 SKILL.md);在那之前手里只有 description 卡片。这就是渐进披露的活样本。

Java 类比:渐进披露 ≈ lazy class loading / Spring `@Lazy` bean——元信息(名/签名)常在,bytecode 首次引用才载入;description = context 里的接口签名,body = 按需加载的实现。

**接 C3**:渐进披露专冲"装了多少"那根轴去。C3-3 头号认知"装了多少/花了多少/用上了多少 是三件事";Skills 是 harness 压"装了多少"的手段。也呼应主线:Skills 活在 harness、不在 model,所以可迁移到任何 harness。

## 关键设计决策

1. **方法 C**:先就地读真 Skills 建概念,再在 DeepSeek 上写最小探针量 token 注入差。定位 = 可迁移模式,重心造最小自己的。
2. **dir-per-skill 结构**(`skills/<name>/SKILL.md`)对齐真 Claude Code。
3. **路由 = 模型自选**(真机制、可观测误路由),而非关键词/嵌入匹配。
4. **加 behavior 探针**:skill 不加新能力、加程序性知识,得有任务让价值显形(C4-1 的教训)。
5. **description 写成"何时用 + 触发短语 + 互斥划界(不用于…那是 X)"**作路由面;互斥句是 digest/review 近义考点不撞车的关键。
6. **note-digest house style 作 behavior 承重点**:`领域标签 · 动词开头≤18字无句末标点 + 固定词表`,是模型默认绝不自发产出的私货,干净隔离"加载→守 / 不加载→普通摘要"。
7. **A/B/C 单一变量**:只差 system prompt;user message/model/解码参数锁死。路由调用 token 单独计、不混进 A/B/C(它是 progressive 自己的成本,诚实单列)。

## 关键代码

`probe_skill_loading.py`(核心,接 C3):`parse_skill` 拆 description/body;`sys_A/B/C` 三种拼法是唯一变量;`route` 只喂卡片让模型选名;`measure` 直连 model 量 input_tokens;`pad_to` 撑大库画曲线。

```python
def sys_C(skills, loaded):
    cards = "\n".join(f"- {s['name']}: {s['description']}" for s in skills)
    sp = BASE_SYS + "\n\n可用技能(仅简介,需要时按名加载详细手册):\n" + cards
    if loaded:
        sp += f"\n\n已加载技能手册:\n## SKILL: {loaded['name']}\n{loaded['body']}"
    return sp   # ← C 把全部 N 张卡片常驻,这是后面"C 也是 O(N)"的根
```

`probe_skill_behavior.py`(接 C1):WITH/WITHOUT 只差 system prompt 里有没有 note-digest 的 body;`check_style` 用三个确定性格式标记判分(含 ` · ` 且标签在词表 / 句末无标点 / 概述≤18字)。

3 个 SKILL.md:note-digest(behavior 承重)、link-discovery(对应 §2 KM agent 链接发现)、weekly-review(与 note-digest 成单篇/多篇对照,撑路由区分度)。

## 结果(Findings)

```
路由(模型只看 description 自选): 4/4 命中(含正确 NONE), 293 token/次

A/B/C input_tokens (真 3 skill, query 固定):
  A 无 skills            : 40
  B naive 全 body 常驻    : 1026
  C progressive 卡片+1body: 653   (B-C 省 373)

库规模曲线:
  N |   B  |   C  | C/B  | B-C
  3 | 1026 |  653 | 0.64 |  373
  6 | 1299 |  821 | 0.63 |  478
 12 | 1845 | 1157 | 0.63 |  688
 24 | 2937 | 1829 | 0.62 | 1108

behavior(note-digest house style): WITHOUT styled 0/5 | WITH styled 2/5(但格式采纳 5/5)
```

### Finding 1 · 模型自选路由 4/4(含正确 NONE)

description 作路由面成立;刻意写的互斥划界句("不用于…那是 X")让 digest/review 近义考点不撞车,普通工具任务正确判 NONE。便宜(293 token/次)。

### Finding 2(头条 + 修正)· 渐进披露不是"平",是"更缓的线性"

B 每多一个(filler)skill +91 token,C 每多一个 +56 token——**两条都线性**,只是斜率不同。根因:**C 把全部 N 张 description 卡片都常驻了,加载所有描述本身就是 O(N)**。所以渐进披露不把 context 成本变 O(1),它把斜率从"每 skill 一个 body"降到"每 skill 一张卡片"。省幅 = 1 − 卡片斜率/body斜率 ≈ **37%**(随 N 缓升、趋近由比值定的天花板 ~38%)。

由此一条更有用的话:**渐进披露的省钱幅度整个由 description:body 体量比决定**。玩具描述写得啰嗦、body 不大 → 比值不极端、只省 37%;真 Claude skill 常是"一句话描述 + 几百行 body + 捆绑脚本" → 比值极端 → 省得多。机制是真的,量级看比例。

### Finding 3 · C 残留的 O(N) 描述层 = C6 检索层钩子

skill 库一旦上千,连"全部描述常驻"都扛不住,就得加**第二层渐进披露**——对描述做检索/索引,不再全装。这是 context engineering 规模化的下一道工序,归 C6(真实产品的答案见下方对照)。

### Finding 4(方法学)· 独立路由调用"双付"了描述成本,是探针产物

我把路由做成独立前置 LLM 调用(为干净量命中率),但那次调用**也把全部卡片发了一遍** → "路由 + 主调用"会把 O(N) 描述成本付两次。**这是探针架构的度量产物,不是渐进披露的固有成本**。真实系统里描述常驻主上下文、模型在同一次前向就决定加载哪个 body,不另起调用、不双付。固有对照只看 C vs B(省 37%);路由的 293 是为测准确率额外花的、不计进 C。

### Finding 5 · behavior:skill 注入 0→5 改变行为(可靠传递约定)

WITHOUT 五条全是自然语言整句摘要(零 house style);WITH 五条**全部**采纳格式骨架——`工程·`/`AI·` 标签(从 body 私有词表选的)、动词开头(梳理/拆解)、句末无标点。**5/5 守住格式结构**。skill 可靠传递了约定。

### Finding 6(修正 + 判分)· 二元判分太粗,长度是能力限非传递限

那 3 个判 plain 的(Python/TypeScript/Git)**全是 ≤18 字这一条超标**,且全因含长 latin 词吃掉字数预算。二元 styled/plain 把"完全没采纳"(WITHOUT 真失败)和"采纳了只漏数值子规则"(WITH 近失)混成同一个 plain。真信号是 0→5 格式采纳率。没守住的 ≤18 字是**模型精确计数的能力上限**,不是 skill 传递失败——"skill 传没传到"(传到了)和"模型能不能执行每条子规则"(计数这条不能)是两件事。

## 认知修正

### 修正 1 · "平" → "更缓的线性"
预判 C 基本平。数据证伪:C 也 O(N),因全部 description 常驻。渐进披露收敛的是 body 那一层(只装命中的 1 个),description 那一层照样线性堆。要逼近平,得对描述再做一层检索(归 C6)。

### 修正 2 · "skill 传递" vs "模型能执行每条规则"要分开
平移 C3"装了/花了/用上了 三件事":skill 装进去了(body 注入)、模型用上了(5/5 套格式),但一条规则(≤18字计数)卡在模型能力上。skill 传递成功 ≠ 每条子规则都被执行;后者受 model 能力约束,与 skill 机制无关。

## 真实产品对照:Claude vs HermesAgent 的加载机制

(本节为机制拔高,对照玩具探针与真货。HermesAgent = Nous Research 开源自进化 agent,与 Claude 共用同一 SKILL.md 开放标准 agentskills.io。)

**共享的三层渐进披露**:Discovery(启动只载 name+description)→ Activation(匹配 description 时载完整 SKILL.md body)→ Execution(再按需载引用文件/执行捆绑脚本)。第三层让单 skill 携带的 context 实际无界。**我们玩具只做了前两层,缺第三层(脚本/引用文件)**。SKILL.md 格式/元数据/渐进披露模式都是通用的,坐实可迁移定位。

| 层 | Claude(Anthropic) | HermesAgent(Nous) |
|---|---|---|
| Discovery | 每 skill name+description 进**系统提示**,~80 token/skill(官方 17 skill 实测,55–235);**每 skill 线性** | `skills_list()` 紧凑列表(~3k token,会话开始载);用 `devops/`、`research/` 分类压住;91 内置 skill |
| Activation | **文件系统读**:模型在自己循环里发 `bash: read SKILL.md` 载入 body | `skill_view(name)` 工具:agent 判断需要时调 |
| Execution | 引用文件按需载(DOCX-JS.md/FORMS.md);`allowed-tools` 限工具 + **脚本执行不消耗 context**(代码不进窗口) | `skill_view(name, file_path)` 只在需要时载某引用文件 |
| 作者/分发 | 人写 / skill-creator 生成,plugin 市场安装,**人策划静态库** | **agent 从经验自创 skill**(学习闭环),复杂任务后常提议存为 skill |

**两处真正分歧**:
1. **谁写 skill**:Claude 人策划 + 市场分发;**HermesAgent 让 agent 从经验自创 skill**,形成自主学习闭环(对比 OpenClaw 的手写分层加载)。Java 类比:Claude 像团队维护的工具 jar;Hermes 像把跑通的流程反编译成 helper 类写回 classpath 的运行时。
2. **加载怎么不破坏缓存(接 C3)**:HermesAgent 把 skill 内容塞进 **user 消息**而非改系统提示,bundle 在调用时生成新 user 消息、不改系统提示,**不让 prompt cache 失效**。**这正是 C3-2"前缀抖动只伤跨对话冷启"被当设计原则用**——别抖前缀,把 skill 注入挪到后缀 user 消息,系统提示前缀保持热。

**回扣探针(本对照的价值)**:

| 我们的发现 | 真实产品对应 |
|---|---|
| F1 模型只看 description 自选 4/4 | 两家激活层都**模型自决**(Claude 发 bash 读 / Hermes 调 skill_view),不靠关键词匹配。玩具测的就是真货核心 |
| F2/F3 description 是 O(N) 地板、要第二层 | Anthropic ~80 token/skill 就是那条线性地板;两家都治——Hermes 用紧凑索引(~3k 封顶)+分类,Anthropic 用按需安装/plugin 策划活跃集。**当初说"第二层归 C6",真实答案就是:别加载全部 skill——靠策划安装、分类、把发现做成工具** |
| F4 独立路由双付(探针产物) | 两家激活都在**同一上下文内**(模型自发 read/skill_view),无"另起调用重发卡片"。**证实双付是探针产物** |
| F5/behavior skill 加约定非新能力 | 真实边界一致:skill 答"怎么跑流程"、记忆答"已达成什么";skill 不改 agent 代码即可上线,tool 有评审/发布开销 → 先做 skill,失败模式清楚了再把脆弱核心提升为 tool |

## 方法注记 / 坑

- **判分粒度**:二元 styled/plain 掩盖了 WITH 的真实信号(格式 5/5、长度 2/5)。可做分级判分(格式采纳 / 长度合规 分开),behavior 探针已在注释里写了反向解读(都高/都低 = house style 没隔离出作用)。
- **路由解析容错**:`route()` 做了"从模型回复里捞合法 name"的兜底(模型可能回"note-digest 技能"而非纯名)。命中率异常低时先分清是真误路由还是解析没捞到。
- **相对路径**:`SKILLS_DIR=Path("skills")` 要在 `code/langgraph-poc/` 下跑(同 run_eval 跑法)。

## 局限 / C5·C6 交接

1. **价值显形靠人造 house-style 任务**(同 C4-1 教训):skill 不加新能力,要专门任务才量得到它对"一致性/程序性知识"的作用。
2. **玩具缺第三层**(脚本/引用文件按需加载、代码不进 context)→ 偏 **C6**(context 编排的脚本层)。
3. **描述层 O(N) 的第二层检索**(F3)→ **C6**:真实产品用策划安装/分类/工具化发现解决。
4. **agent 自创 skill 的学习闭环**(HermesAgent)→ 偏 **C5**(agent 自主性 / 多 agent)。
5. **cache_read 未深究**:A/B/C 每档不同前缀基本冷,cache 信号非本节重点。

## C4 模块小结(session 22–23)

| 节 | 产出 | 一句话 |
|---|---|---|
| C4-1 | Planning 独立模块 + Plan-Execute 探针对照 ReAct | 本任务套上 planning 价值恒零、成本随复杂度上升;ReAct/Plan-Execute 两模式归位 + 其他设计模式拔高 |
| C4-2 | Skills 渐进披露自建 + 双探针 + 真实产品对照 | 渐进披露是更缓线性非平(省幅=desc:body 比值);skill 可靠传约定;Skills 是可迁移 harness 模式 |

**C4 把"两个没碰过的概念"从空白变成系统理解 + 机器上可复现的数**:Planning 何时该从 ReAct 拎出来(及它的代价)、Skills 渐进披露怎么压 context 预算、skill 与 tool/MCP/memory 的边界、真实产品(Claude/HermesAgent)怎么工程化加载。贯穿纪律兑现:机制+代码绑定、validate-first(单一变量、路由 token 单列)、抵制蔓延(探针独立、第三层/检索层不越界进 C6)、诚实标注(planning 价值未显形、判分粒度太粗、双付是探针产物都如实记)、认知修正可追溯(平→缓线性、塌缩在执行期、传递 vs 能执行)。

JD 对照:`Skills` 从"❌ 没接触过"可勾为已补(作为可迁移 context-engineering 模式系统化);`Planning` 从"⚠️ ReAct 里隐含"可勾为已作为独立模块补完。

## 下一步:C5 或 C6

C4 收官。按 §14.5 规划,下一模块在 C5(多 agent)与 C6(context engineering 系统化)之间。本节留了两个明确接口:HermesAgent 的 agent 自创 skill 学习闭环 → C5;Skills 第三层(脚本/引用文件)+ 描述层检索 → C6。建议新开对话启动,开头先读 CLAUDE.md 存档点。

## 相关文件

- [[CLAUDE]] — 项目档案 + 第五阶段规划(C4 收官后第 14 节已更新)
- [[session-22-planning]] — C4-1
- [[session-21-context-window]] — C3-3 / C3 收官
- `code/langgraph-poc/probe_skill_loading.py` — 本节产出:渐进披露 token 经济学探针(A/B/C + 库规模曲线 + 路由命中)
- `code/langgraph-poc/probe_skill_behavior.py` — 本节产出:house-style behavior 探针(WITH/WITHOUT)
- `code/langgraph-poc/skills/{note-digest,link-discovery,weekly-review}/SKILL.md` — 本节产出:最小 skill 库
- `eval/results/skill_loading_probe.json` — 探针落盘数据

## 来源(真实产品对照部分)

- Anthropic Agent Skills:platform.claude.com 文档、agentskills.io、官方 skills repo 的 token 实测分析(swirlai)、inference.sh 开放标准综述。
- HermesAgent:hermes-agent.nousresearch.com 官方文档(Working with Skills / Skills System)、Nous Research 自进化机制报道、SKILL.md authoring 实践(glukhov.org)。
- 均为 2026-01 至 2026-05 网络资料,具体加载数字以官方文档为准(随版本变)。
