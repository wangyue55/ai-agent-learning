---
date: 2026-05-29
type: retrospective
tags: [Agent, AI, KVCache, DeepSeek, LangChain, Eval]
project: ai-agent-learning
status: active
---

# Session 19 · C3-1 · KV Cache 机制 + 最小观测(C3 开篇)

第五阶段 C3 模块第一节。把"KV cache / prompt caching"这个一直摸过边、没系统化的缺口,**用机制讲解 + 代码实测绑死**:每条机制都用直连 DeepSeek 的探针在自己机器上看见一次。结果干净:命中、字段位置、流式行为三条当场钉死;延迟收益(P2)在小 context 下测不出来——而这换来一条比原预测更利的认知。

## 本节目标

1. 系统理解 KV cache 机制:为什么能 cache、省 prefill 不省 decode、命中条件(前缀精确 + 64 块对齐)。
2. **机制不空讲**:写最小探针直连 model(不走 graph / eval,单一变量),把"caching 省"变成机器上的数。
3. 验四条预测 P1-P4,凡能廉价证伪的当场证伪。

## 核心机制(讲解)

- **KV cache 是什么**:attention 里每个 token 算 Key/Value 向量。固定前缀的 K/V 每次都一样,缓存下来就能跳过重算。DeepSeek 做成硬盘上的 prefix 缓存,只匹配输入前缀。
- **省 prefill 不省 decode**:一次推理分 prefill(并行处理全部输入、算每 token 的 K/V,长 prompt 开销在此)和 decode(逐 token 生成)。cache 省的是 prefill 重算;输出仍要计算、受 temperature 影响、带随机性。→ 解释 P3。
- **命中条件 = 前缀逐 token 精确 + 64 块对齐**:A+B 后发 A+B+C 命中 A+B;A+B 后发 A+C 只共享 A。改动 prompt 靠前任何东西会让它之后的缓存全作废。→ "稳定内容放最前"成 harness 铁律的根。
- **省什么**:cost(命中输入约比未命中便宜 50 倍)+ 首 token 延迟(prefill 被跳过,TTFT 降)。但两者性质不同——见 Finding。

## 关键设计决策

### 1. 探针直连 model,不走 graph / eval = C3-1 单一变量

观测的是模型 cache 行为本身,不是 agent。探针自己 `load_dotenv()`(session-17 教训:不走 common.py 的脚本必须自己 load),自己构造 `ChatDeepSeek` 以控制 streaming 轴,不 import common 的 model(那个锁死 streaming=True)。同 session-18"协议层单独 smoke"的隔离思路。

### 2. 用 nonce 放前缀最前,保证"冷调用"是真冷

每个实验 / 样本生成独立 nonce 置于前缀第 0 位:不同 nonce → 前缀第 0 位就不同 → 实验间互不串缓存,且每次重跑脚本都是全新前缀。这是让 cold/warm 对比成立的前提。

### 3. 测 latency 用配对 + 分布,不用单点(噪声地板纪律递归)

第一版 latency 探针 n=1 失败后,改成每样本独立 nonce 冷→热配对、收 N 对看 `cold_ttft - warm_ttft` 分布,并把前缀做大让效应超过抖动。session-16 对 verdict 的噪声地板纪律,这次递归用到 latency。

## 关键代码

### 文件布局(C3-1 产出三个工件)

```
probe_cache.py            (新) 2×2 矩阵: {streaming 关/开}×{冷/热}, 验 P1/P3/P4
verify_streaming.py       (新) 隔离验证流式真实性 + 定位 raw usage 为何空
probe_cache_latency.py    (新) 大前缀 + 配对 N, 追 P2 的 TTFT 信号
```

### 命中数怎么取(C3-1 最实用的一条)

```python
# 非流式: 三处都有, 数值一致 (2048)
resp.response_metadata["token_usage"]["prompt_cache_hit_tokens"]      # vendor raw
resp.response_metadata["token_usage"]["prompt_tokens_details"]["cached_tokens"]  # OpenAI 嵌套
resp.usage_metadata["input_token_details"]["cache_read"]             # LangChain 归一化

# 流式: 前两个所在的 response_metadata.token_usage = {} 空!
# 只剩 → usage_metadata.input_token_details.cache_read 活着
# miss 用减法重建: input_tokens - cache_read
```

## 结果

### P1 · 命中确认 + 多挖两层

非流式冷调用 hit=0/miss=2143;热调用(逐字相同)hit=**2048**/miss=95,**hit_rate=95.6%**。两个额外发现:
- **字段三处一致**(vendor `prompt_cache_hit_tokens` / OpenAI `cached_tokens` / LangChain `cache_read` 全 2048)——推翻开测前"LangChain 可能丢 cache 信息"的猜测,它其实归一化进了标准字段。
- **64 块对齐被看见**:命中落在 2048 = 32×64 边界,尾 95 token 留 miss。**逐字节相同也不到 100% 命中**,正对应文档 best-effort。

### P3 · output 不受 cache 影响 → 确认

冷热 completion 都是 25。cache 只省 prefill,decode 照算——和机制严丝合缝。

### P4 · 流式吞 vendor 字段,但标准字段保命 → 确认且有救

流式两格 `response_metadata.token_usage` = `{}` 空(vendor 的 hit/miss 被流式聚合丢了),但 `stream_usage=True` 生效,`usage_metadata.input_token_details.cache_read=2048` 活着。**缓存机制对流式透明,变的只是上报字段。** 已用 `verify_streaming.py` 隔离确认:末个 chunk 原始 response_metadata 也没 token_usage → 是 LangChain 流式固有行为,非聚合 bug。

### P2 · TTFT 下降在 ≤8K 没浮出来

大前缀(8121 token)+ N=5 配对,Δ 中位 = **-0.009s**,cold/warm 两堆完全重叠(cold 单列就从 0.29 抖到 0.97)。warm 命中率 99%(确认热调用真命中,对比有效)。**按"Δ 明显>0 且远超抖动"的判据,P2 没成立**——8K prefill 的省时小于这条连接 ~0.5s 的抖动地板。

## Finding(头条)· cost 与 latency 是两种不同噪声地板的信号

这是 C3-1 比原 P2 更利的产出:
- **cost 省是确定性计数**(prefill 的 token 按 hit/miss 拆账),**任何前缀长度当场可见**,8K 就 99%。
- **latency 省是统计性的**,要等"prefill 物理省时 > RTT 抖动"才浮出来。
- 推论:**在 agent 典型的几 K context 下,cache 是成本杠杆,不是提速手段**;指望它降延迟得是大 context 场景。这条直接是"对模型行为有判断"的料。

## 踩坑记录

### 坑 12 · 流式聚合吞掉 vendor 特有 usage 字段

- **现象**:流式调用下 `response_metadata.token_usage` 是空 `{}`,`prompt_cache_hit_tokens` / `miss` 取不到;非流式同字段齐全。
- **根因**:LangChain 流式不重建 vendor 原样 usage 字典。命中数只通过 LangChain 归一化的 `usage_metadata.input_token_details.cache_read` 透出。
- **解决**:取 cache 命中一律走 `usage_metadata.input_token_details.cache_read`,miss 用 `input_tokens - cache_read` 重建。
- **教训**:**vendor raw 字段(`response_metadata.token_usage`)在流式下不可靠,只有 LangChain 归一化的那份(`usage_metadata`)跨流式/非流式稳定。** Java 类比:usage_metadata 像面向 `java.sql.ResultSet` 接口编程(可移植);response_metadata.token_usage 像 cast 成 `OracleResultSet` 拿厂商专有方法——流式那次只拿到了标准接口,cast 不出厂商对象。与坑 7/坑 9 同根:"OpenAI 兼容"标签下,序列化/上报路径各处有暗礁,每条 IO 路径都得重测。

### 坑 13(轻)· 探针前缀 token 估算偏小,延迟实验没做够大

- **现象**:`REPEAT_BLOCK=100` 本想要 ~2 万 token 前缀,实测只 8121(稳定块每段才 ~81 token,比估的短一半多)。
- **影响**:8K 量级 prefill 省时不够压过抖动,P2 没浮出来。
- **教训**:**做"让效应超过噪声"的实验,效应规模要先量准再开跑,别凭字符数估 token。** 改 `REPEAT_BLOCK` 即可放大,但本节决定就此收口(成本/延迟不对称已证完,P2 机制已讲清,只差"看见"的快感)。

## 认知修正

### 修正 1 · "LangChain 可能丢 cache 信息"——被自己的探针驳掉

开测前的担心是 LangChain 不透 vendor cache 字段。数据驳了一半也确认了一半:非流式下三处都有且归一化进标准字段(担心错);流式才丢 vendor raw,但标准 `cache_read` 保命(担心对一半)。尺让"被错"廉价——具体假设 → 廉价验证 → 反向更新,C3 第一次兑现。

### 修正 2 · 原 P2"cache→TTFT 下降"太粗,精确成"两种信号不同噪声地板"

cache 降延迟这句作为口号对,但不分场景就误导。精确表述:cost 确定性可见 / latency 受噪声地板约束,**小 context 下 cache 是纯成本杠杆**。也顺带解释了 session-18 局限 3 那句"体感慢但没数"——latency 本就要 N 次 + 足够大效应才量得出。

### 修正 3 · 噪声地板纪律可递归到任何带噪信号

session-16 是对 verdict,session-17 递归到 judge,本节递归到 latency。模式一致:非确定性信号不能单点下结论,要看分布、要把效应做到超过地板。这条已是项目的通用反射。

## 局限

1. **P2 没"看见",只"讲清"**。8K 量级下 TTFT 下降淹在抖动里;要看见得把前缀推到 ~10 万 token 量级,本节没做。结论"小 context 下 cache 是成本杠杆"是基于"prefill 省时 < 实测抖动地板"的合理推断,不是大 context 实证。
2. **只测了 DeepSeek 自动 cache**。前缀精确命中、64 块对齐是 DeepSeek 行为;Anthropic 显式断点、Gemini 缓存对象、vLLM/SGLang 裸 KV 的契约都没碰——留给 C3-2。
3. **没在真 harness 上测**。命中数取法在独立探针上验了,但 common.py 那条 `streaming=True` 的 model 走 `app.invoke`(invoke-on-streaming-model,与探针的 `.stream()` 路径略不同),真 harness 的 usage 路径 C3-2 要再核一次。
4. **64 块对齐的精确边界没深究**(为何 2048 不是 2112)。够用的结论是 64 对齐 + 尾部留 miss,实现细节没追。

## C3-1 小结

C3 第一节把"KV cache 机制"从概念落成机器上能复现的数:命中(P1)、output 不变(P3)、流式取数路径(P4)三条钉死;延迟收益(P2)讲清但没看见,换来"cost/latency 两种噪声地板"的更利认知。**机制 + 代码绑定的学法跑通**:讲机制 → 写探针看见 → 数据回扣 / 廉价驳假设。

贯穿纪律兑现:**单一变量**(探针直连 model、latency 探针只动前缀)、**validate-first**(流式真实性单独隔离验过才信 P4,warm 命中率当 sanity check)、**噪声地板纪律**(配对 + 分布,递归到 latency)、**抵制蔓延**(前缀打断实验留 C3-2 不混入)。

## 下一步:C3-2

带三块进 C3-2:(1) 取命中走 `usage_metadata.input_token_details.cache_read`(真 harness 是 streaming);(2) 命中是前缀精确 + 64 块对齐;(3) 对照集 DeepSeek(自动,实测)× Anthropic(显式断点)× vLLM/SGLang(裸 KV,只读)。C3-2 在真 harness 上对照"前缀稳定 vs 抖动"的命中率,并接 Anthropic 显式断点作对照。CLAUDE.md 第 14 节进度按 §14.4 留到整个 C3 收官时一并更新。

## 相关文件

- [[CLAUDE]] — 项目档案 + 第五阶段规划
- [[session-17-llm-judge]] — C1-3(C1 收官 + 贯穿纪律)
- [[session-18-mcp]] — C2 收官(eval-as-instrument 模式跑通,本节沿用其隔离思路)
- `code/langgraph-poc/probe_cache.py` — 本节产出:2×2 矩阵探针,验 P1/P3/P4
- `code/langgraph-poc/verify_streaming.py` — 本节产出:隔离验证流式真实性
- `code/langgraph-poc/probe_cache_latency.py` — 本节产出:大前缀 + 配对追 P2
- `code/langgraph-poc/common.py` — model(streaming=True)= 真 harness 的 usage 路径,C3-2 复核
