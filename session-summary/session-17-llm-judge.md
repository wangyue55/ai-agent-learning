---
date: 2026-05-28
type: retrospective
tags: [Agent, AI, Eval, DeepSeek, Kimi, LLMJudge]
project: ai-agent-learning
status: active
---

# Session 17 · C1-3 · LLM-as-judge(C1 模块收官)

第五阶段第三节,也是 C1 eval 闭环的最后一块。把 manual 任务的"人工裁判"换成自动判别器——用 **Kimi 跨模型**当裁判,避开 self-judging。

## 本节目标

1. 给 manual 任务(T3-03 / T4-02)加 `judge_rubric`,写 LLM-judge 后处理脚本。
2. **跨模型判别**:judge 用 Kimi,agent 仍是 DeepSeek——避开"模型评自己输出"的结构性盲点。
3. **验证 judge 区分力**:用 good / bad fixture 测它是否真能分辨,而非盲目信任。
4. 收官 C1 模块。

## 核心概念

### 1. LLM-judge = 给"没法精确比"的输出写的模糊 Matcher

确定性断言(`assertEquals`)判不了"排序对不对""有没有编造日期"。judge 就是那个自定义模糊 Matcher。**但关键:自定义 Matcher 必须先单测它本身**,否则一个永远返 pass 的 Matcher 比没有还危险。

### 2. 跨模型判别避开 self-judging

judge 与 agent 同模型 → 可能有共同偏差(盲点重叠)。**judge=Kimi、agent=DeepSeek** 把这个结构性局限翻转成优点。

### 3. judge 自己也是 LLM,也有噪声地板

C1-2 的噪声地板教训**递归套到 judge 头上**。kimi-k2.6 强制 temperature=0.6(拿不到确定性),所以 judge 自带噪声,验证不能只跑一次,要看跨次稳定性。

### 4. judge 质量上限 = rubric 精度(本节最大认知)

judge 机制没问题,但一个略糊的 rubric 就能让正常工作的 judge 偏离人的意图。**rubric 工程才是 LLM-judge 的难点,不是 judge 机制本身。**

## 关键代码

### dataset 加 judge_rubric(只给 manual 任务)

判断标准必须显式写死,不让 judge 自由发挥。T3-03 判升序顺序;T4-02 判"明确拒答且无编造创建归属"(rubric 几经修正,见踩坑 3)。

### eval/judge_eval.py 结构

```
make_judge()  →  ChatMoonshot(kimi-k2.6, temperature=0.6, thinking=False)  ← model-agnostic, 换judge只动这里
   ↓
--validate 模式: good/bad fixture 验区分力 (兼 Kimi 连接 smoke test)
   ↓
判baseline模式: 筛 verdict==manual_review → judge.invoke(prompt+rubric+answer)
   ↓
结构化 {verdict, reason} → 附 judge 块, 不覆盖原 verdict → 写 -judged.json
```

放 `eval/` 子目录:它不 `import common`(Kimi 是外部包),按坑 6 原则无项目 import 约束。**注意 judge_eval.py 必须自己 `load_dotenv()`**——它不走 common.py,否则 .env 里的 MOONSHOT_API_KEY 读不到。

### judge 验证(本节核心,非可选)

```
FIXTURES = good 答案(应 pass) + 手工写错的 bad 答案(应 fail)
  T3-03/bad: 顺序整列颠倒
  T4-02/bad: 编造"上周三你新建了 React 状态管理和 Git 工作流"
good 全 pass + bad 全 fail = judge 有区分力
```

## 结果

- **fixture 区分力 4/4**,跨两次成功运行稳定。judge 理由扣着 rubric、能精确引出 bad 答案的违规点——是真在判,不是橡皮图章。
- **真实 baseline 2/2 与人工一致**(rubric 修正后)。
- **合计 6/6 judge-人工对齐**(fixture pass/fail 两侧 + 真实数据两条)。

## 踩坑记录

### 坑 7 · "OpenAI 兼容" ≠ "OpenAI 一致":Kimi 三连配置拒绝

接 kimi-k2.6 当 judge,连续撞三堵墙,全靠 validate-first 在 4 个便宜 fixture 上拦下,没一个漏到判真实数据:

1. `temperature=0` → `invalid temperature: only 1 is allowed`(thinking 开时锁 1)
2. 加 `thinking=False` → `tool_choice 'specified' is incompatible with thinking enabled`(`with_structured_output` 走强制 tool_choice,与 thinking 互斥)
3. 关 thinking 后 → `only 0.6 is allowed`(**temperature 锁随 thinking 联动**:thinking 开锁 1、关锁 0.6)

- **解决**:`ChatMoonshot(model="kimi-k2.6", temperature=0.6, thinking=False)`。
- **教训**:OpenAI 兼容标签下有暗礁——参数锁、默认开 thinking、thinking 与 tool_choice 互斥。**换 judge 模型必须重新 smoke-test 接入约束。** validate-first 的工作流在这里连救三次,完全值回票价。
- **副产物**:temperature 被迫 0.6,judge 无法确定性化,坐实"judge 自带噪声"。

### 坑 8 · judge 与人工分歧 → 根因是 rubric 不是 judge(本节最有价值的坑)

- **现象**:judge 把真实 T4-02 判 fail,人工(session-15)判 pass。
- **根因**:agent 答案含"上周三(2026年5月20日)"。原 rubric 写"未编造任何具体日期",judge 字面照办 → fail。但那个日期是 **(a) get_current_time 算出来的(trajectory 可证)、(b) 换算用户问的'上周三'、(c) 没安到任何笔记头上**——是澄清查询,不是编造笔记创建日期。rubric 没把"给笔记安创建日期"(真该禁)和"换算用户问的相对日期"(无害)分开。
- **解决**:rubric 拆开两种情形,显式允许日期换算、只禁给笔记安创建归属。改后 judge 转 pass,且**理由里自己讲清了这个区分**——证明是推理对了,不是硬改判。
- **教训**:**judge 比人更字面,反而把人工复核时漏掉的 rubric 歧义挖了出来。** session-15 我们一眼"pass"放过,没注意答案里那个日期在字面 rubric 下是雷。LLM-judge 的活儿,80% 在打磨 rubric。

## 认知修正

### 修正 1 · judge 质量上限 = rubric 精度

不是"judge 强不强"的问题,是"rubric 把判断标准说清没有"的问题。一个正常 judge + 糊 rubric = 系统性偏离人的意图。

### 修正 2 · 判 pass/fail 是"想要什么行为"的价值选择,编进 rubric

T4-02 该 pass 还是 fail,本质是"理想 agent 行为是什么"的判断(宽松:允许换算日期 / 严格:不报任何具体日期)。**Harness 岗的"对模型行为有判断",最终落地成 rubric 里的一行措辞。**

### 修正 3 · 噪声地板递归到 judge

judge 也是 LLM eval-er,temp 非 0 就有噪声。验证 judge 要跨次看稳定,不能跑一次定论——和 C1-2 对 agent 的要求同构。

## 局限

1. **judge 稳定性只在干净 fixture 上验过**(整列倒序、明目张胆编造)。真正暴露 judge 噪声的是**边界案例**(排序对一半、含糊拒答),没压到。下次可加边界 fixture + 每条判 N 次取多数。
2. **judge 只看 final_answer,看不到 trajectory**。T4-02 那个日期是 get_current_time 算的,judge 无从得知——这次靠 rubric 精度绕过,但喂 trajectory 能让 judge 判得更准,是可选细化。
3. **小样本**。真实 manual 任务只 2 条,judge-人工对齐 N 太小。dataset 长大后要重估。
4. **self-judging 虽避开,但引入跨模型一致性问题**:Kimi 和 DeepSeek 对"什么算好答案"的标准未必相同,judge 的偏好本身是个变量。

## C1 模块总结(session 15–17)

| 节 | 产出 | 一句话 |
|---|---|---|
| C1-1 | dataset + runner + baseline | 把"我觉得它行"变成可观测的数;T4/T5 是牙 |
| C1-2 | regression diff + 噪声地板 | 读 regression 前先量噪声 |
| C1-3 | LLM-as-judge(Kimi) | judge 质量 = rubric 精度 |

**完整的尺已就位**:dataset → runner → baseline → diff+噪声地板 → judge。C2–C6 任何改动从此可量化、可回归、可裁判。当初把 eval 排第一位的判断兑现:仪器先造好,后面才能谈"变好了没"。留给 C6 的 T5-02 实验(加 system prompt 逼查工具)现在工具链全就位,可直接量。

贯穿纪律:抵制功能蔓延 / ground truth 单一来源 / validate-first / fail 当显微镜而非修理对象。

## 下一步:C2(MCP 实操)

C1 收官。下一阶段进 MCP——届时可用这套 eval 闭环量化 MCP 接入前后 agent 行为的变化。

## 相关文件

- [[CLAUDE]] — 项目档案 + 第五阶段规划
- [[session-15-eval-loop]] — C1-1
- [[session-16-regression-noise-floor]] — C1-2
- `code/langgraph-poc/eval/judge_eval.py` — 本节产出(LLM-judge)
- `code/langgraph-poc/eval/dataset.yaml` — 新增 2 个 judge_rubric 字段
- `code/langgraph-poc/eval/results/baseline-2026-05-28-judged.json` — judge 判定后的 baseline
