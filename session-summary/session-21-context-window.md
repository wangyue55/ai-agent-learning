---
date: 2026-05-29
type: retrospective
tags: [Agent, AI, ContextWindow, KVCache, ContextRot, DeepSeek, Eval]
project: ai-agent-learning
status: active
---

# Session 21 · C3-3 · Context Window 机制(C3 收官)

C3 收尾节。C3-1 看清 KV cache(attention 的 K/V 复用),C3-2 看清 prompt caching(前缀复用怎么暴露),C3-3 补承载这一切的容器——**context window 本身**。一个观测脚本量三条随长度变化的曲线,把"window 不免费""cache 让长 context 经济可行"变成机器上的数;context rot 作为 window 最反直觉的机制只讲不测(按 C3/C6 划界,编排归 C6)。

## 本节目标

1. 系统理解 context window:是什么、上限由什么决定、为什么塞满会变慢变贵。
2. 用一个观测脚本量三条曲线(input_tokens / cache_read / 延迟 vs context 长度),每条对应一个机制点。
3. 把 cache 与 window 的经济学讲透:为什么 prompt caching 让长 context 可承受。
4. context rot:window ≠ 有效 context(只讲机制,不写代码)。收官 C3。

## 核心机制(讲解)

三者关系先理清:
- **window** = 模型一次能看的 token 上限(deepseek-chat 现 V4 量级,上限按文档,但命中机制与上限无关)。
- **KV cache** = window 里每个 token 的 K/V 张量。
- **prompt caching** = window 的稳定前缀那部分 K/V 不用重算。
即:window 是容器,KV cache 是容器里每个 token 的状态,prompt caching 是"容器前段状态可复用"。

- **上限由什么决定**:不是单一数字,是位置编码能外推多远 + 训练时见过多长 + 显存能放下多大 KV cache,三者约束。
- **为什么塞满变慢变贵**:attention 对序列长度超线性、KV cache 随 token 数线性吃显存。长 context 的钱烧在 prefill(算全部 K/V)。
- **cache 的经济学**(本节接合点):长稳定前缀只在首次付全价 prefill,之后命中近乎免费 → "带一大段固定上下文"从烧钱变可承受。
- **context rot**:window 没满不等于内容都被有效利用,见 Finding 4。

## 关键设计决策

### 1. 直连 model,不走 app(单一变量)

要精确控制注入 context 的长度、做干净的"稳定前缀 + 短后缀",走 agent 会被工具循环搅乱长度。同 C3-1/Step 3 的隔离思路:观测机制本身就直连 model。

### 2. 三条曲线 ↔ 三个机制点,latency 诚实标注

input_tokens(机制点 1,确定性必成立)、cache_read 冷/热(机制点 2,经济性)、cold_ttft vs 长度(机制点 3)。机制点 3 带 C3-1 P2 的预判:中小尺度淹在噪声里,**诚实标注而非硬凑**,重心放确定性的 1、2。开测前用户问到"1M window 这测试够不够",对齐结论:cost/cache 信号任何尺度都清楚,latency 要十万量级才显形——本节选保持现状(不拉大档位、不烧那几毛钱),latency 如实记"未显形"。

### 3. context rot 只讲不测

它是模型能力属性,要 needle-in-haystack 检索任务才测得到,属 agent 能力评测、不是 cache/cost 这条线。按 C3/C6 划界,现象与机制讲透,对抗策略(精简/重排/compaction)归 C6。

## 关键代码

`probe_context_scaling.py`:5 个长度档,每档换 nonce 做干净冷→热对照取 cache_read,另跑 N 次取延迟中位压噪。命中走 `usage_metadata.input_token_details.cache_read`(C3-2 确认的路径)。

```python
def build_prefix(nonce, target_tokens):
    reps = max(1, target_tokens // TOK_PER_BLOCK)
    return f"[nonce:{nonce}]\n" + (BLOCK + "\n") * reps   # nonce 保证冷档真冷
```

## 结果

```
 target | input_tok | cold_hit | warm_hit | warm_rate | cold_ttft_med | warm_ttft
    500 |       243 |        0 |      128 |     0.527 |         0.253 |     0.221
   1000 |       466 |        0 |      384 |     0.824 |         0.221 |     0.216
   2000 |       949 |        0 |      896 |     0.944 |         0.232 |     0.228
   4000 |      1870 |        0 |     1792 |     0.958 |         0.233 |     0.263
   8000 |      3722 |        0 |     3712 |     0.997 |         0.229 |     0.234
```

### Finding 1 · input_tokens 随注入线性涨 → 确认

243→466→949→1870→3722,每档约翻倍。context 占用是真金白银,window 不免费。(注:实测比 target 低——TOK_PER_BLOCK=80 估高了,中文块实际每段 ~40 token,不影响曲线形状。)

### Finding 2(头条)· 缓存有"最低长度门槛",前缀越长边际效率越高

cold_hit 五档全 0(真冷),warm_hit 全是 128 的倍数(128/384/896/1792/3712,128=2×64)。关键是 **warm_rate 不恒定、随长度爬升**:0.527→0.824→0.944→0.958→**0.997**。

机制:cache 按 64 块存,**没命中的尾巴**(不足一块的尾 + user 后缀)是近似固定开销(~10–115 token)。前缀短时这段固定开销占比大(500 档 input 243、miss 115 → 命中才 53%);context 越长,固定开销被摊薄,命中率趋 1。

这把"prompt caching 让长 context 经济可行"精确化:**不只是"长前缀能缓存",而是"前缀越长缓存的边际效率越高"**。8K 档热调用 99.7% 白嫖,500 档只有 53%。短 context 用缓存亏在固定开销,长 context 才把缓存的便宜吃满。口号变成了带斜率的曲线。

### Finding 3 · cold_ttft 随长度不动,如其所料淹在噪声

五档全挤 ~0.23s,与长度无关;warm_ttft 同样平。8K 量级 prefill 时间远小于网络抖动 —— C3-1 P2 的直接延续:cost 信号(命中 token)任何尺度确定可见,latency 信号要 prefill 物理时间超过噪声地板(十万量级)才显形。诚实标注"本尺度未显形",非失败。

### Finding 4(只讲不测)· context rot:window ≠ 有效 context

window 没满 ≠ 模型有效利用了里面全部内容。context 越长,对**中间段**的有效利用率越低("lost in the middle":关键事实埋长 context 中部常找不到,放首尾就找得到)。根因是 attention 长序列的位置偏置(首尾权重高、中间塌陷),且这是**模型能力属性,不随 cache/cost 改变**——8K 全命中、一分钱没多花,不代表模型把 8K 都"读进去"了。

对 harness 的判断:**input_tokens 说"装了多少"、cache_read 说"花了多少"、有效利用率说"模型用上了多少"——三者要分开看**。量 rot 要 needle-in-haystack 检索任务(agent 能力评测,非 cache 线);对抗策略归 C6。

## 认知修正

### 修正 1 · "长 context 能缓存"升级成"缓存边际效率随长度上升"

开测前的理解停在"长稳定前缀能命中"。Finding 2 的 warm_rate 爬升曲线精确化:缓存有最低长度门槛(固定 miss 尾巴),短 context 用缓存不划算,长 context 才把便宜吃满。经济性是条带斜率的曲线,不是开关。

### 修正 2 · window 上限与 cache 命中机制无关,别混淆

开测前隐约把"1M 大窗口"和"缓存能力"绑在一起想。厘清:命中是 64 块 + 前缀精确,在 500 token 和 500K token 上是同一个机制,与 window 上限是 1M 还是 128K 无关。大窗口让你能放更多,不改变缓存怎么命中。

### 修正 3 · "装了多少 / 花了多少 / 用上了多少"是三件事

最大认知。input_tokens、cache_read、有效利用率(context rot)是三个正交维度。harness 工程师容易只盯前两个(可计费、可观测),但第三个(模型真用上多少)才决定答案质量,且要专门评测才看得见。

## 局限

1. **latency 曲线本尺度未显形**(主动选择)。要十万量级 + 单调档位才看得见 prefill 主导,本节为省成本没做,留作"P2 完整收口"的可选项。
2. **context rot 只讲未测**。没真跑 needle-in-haystack,"lost in the middle"是文献机制 + 推断,非本项目实证。要测是另一个探针、偏能力评测。
3. **TOK_PER_BLOCK 估偏**,档位实际长度比标称低一半,不影响曲线形状但绝对长度不准。要精确控长得先标定每块真实 token 数。
4. **只在 deepseek-chat 单 model 上量**。warm_rate 爬升曲线的具体斜率、64 块门槛是 DeepSeek 行为,其他 provider 的门槛/折扣不同。

---

## C3 模块小结(session 19–21)

| 节 | 产出 | 一句话 |
|---|---|---|
| C3-1 | KV cache 机制 + 独立探针 | 省 prefill 不省 decode;cost 确定可见 / latency 受噪声地板 |
| C3-2 | cache 接进真 harness + provider 对照 | 工具前缀永久热;前缀抖动只伤跨对话冷启;自动/显式/裸 KV 三派同机制 |
| C3-3 | context window 机制 + 观测 | window 不免费;缓存边际效率随长度上升;装了/花了/用上了是三件事 |

**KV Cache / Context 机制从"摸过边"变成"系统理解 + 机器上可复现的数"**:KV cache 怎么复用、prompt caching 怎么暴露(自动/显式/裸 KV)、context window 怎么承载、cache 怎么让长 context 经济可行、context rot 为何让 window ≠ 有效 context。每条机制都有探针实测或文档机制锚定。

C3 把 C1 造的尺第二次扩了用途(C2 量功能、C3 量 cache 特性),并三次递归噪声地板纪律(verdict→judge→latency/cache)。贯穿纪律兑现:**机制+代码绑定**(每个机制点配探针看见)、**validate-first**(每条 IO/取数路径先验)、**单一变量**(探针直连 model、抖动只动前缀、观测纯事后)、**抵制蔓延**(实验用独立探针不塞 runner、latency 不硬凑、rot 不越界进能力评测)、**诚实标注**(P2/latency 测不出就说测不出)。

JD 对照:`KV Cache` 从"⚠️ 摸到边没系统理解"可勾为已补;`Context Engineering` 的机制层(window/cache/rot)已系统化,工程层(compaction/编排)留 C6。

## 下一步:C4

C3 收官。下一模块 C4 · Skills + Planning——两个没碰过的概念:Claude Code 的 Skills 机制、planning 作为独立模块。建议按 §14.4 新开对话启动,开头先读 CLAUDE.md 存档点。

## 相关文件

- [[CLAUDE]] — 项目档案 + 第五阶段规划(C3 收官后第 14 节已更新)
- [[session-19-kv-cache]] — C3-1
- [[session-20-cache-harness]] — C3-2
- `code/langgraph-poc/probe_context_scaling.py` — 本节产出:三条 context 长度曲线
- `code/langgraph-poc/probe_cache.py` / `verify_streaming.py` / `probe_cache_latency.py` — C3-1 探针
- `code/langgraph-poc/verify_harness_usage.py` / `probe_prefix_jitter.py` — C3-2 探针
- `code/langgraph-poc/run_eval.py` — C3-2 接入 cache 观测
