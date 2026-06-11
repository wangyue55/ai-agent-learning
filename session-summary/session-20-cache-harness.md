---
date: 2026-05-29
type: retrospective
tags: [Agent, AI, KVCache, PromptCaching, DeepSeek, Anthropic, vLLM, Eval]
project: ai-agent-learning
status: active
---

# Session 20 · C3-2 · Cache 接进真 harness + provider 设计空间

C3 第二节。C3-1 在独立探针上把 KV cache 机制看清,C3-2 **把 cache 观测接进真 eval harness**——看 agent 实跑时的命中模式,再把"前缀抖动"反模式亲手做出来量一次,最后横向铺开 provider 设计空间。eval-as-instrument 第二次兑现:这次量的不是"功能变没变",是"agent 这个形状对 cache 友不友好、harness 哪个设计决策动了命中"。

## 本节目标

1. 把 cache 命中(逐 LLM 调用的 cache_read)接进 run_eval,跑全 dataset 看真实命中模式。
2. 把"易变内容放最前"反模式做成对照实验,量工具前缀缓存塌不塌。
3. provider 设计空间只读对照:自动(DeepSeek/OpenAI)→ 显式(Anthropic)→ 裸 KV(vLLM/SGLang)。
4. 收口 C3-2。

## 关键设计决策

### 1. callback-free 取数,不用 callback

两条路都能逐调用拿 cache_read:callback-free(事后遍历 `result["messages"]` 的 AIMessage,读 `usage_metadata.input_token_details.cache_read`)vs callback(注册 `on_llm_end` 监听器)。选 callback-free——它跟 run_eval 现有的 `extract_trajectory/step_count` 同构(同一调用点、同一风格、单一来源),moving parts 最少,per-call 粒度天然有(每条 AIMessage = 一次 LLM 调用)。callback 唯一独占优势是"graph 裁剪 messages 后仍能在调用当下抓到 usage"——现在没 compaction、messages 全留,用不上;等 C6 上 compaction 再回来考虑。

### 2. Step 0 先验真 harness 透不透(validate-first)

C3-1 局限 3:真 harness 走 `app.ainvoke` + common 的 model(streaming=True 但**没设 stream_usage**),和探针的 `.stream()` 路径不同,必须实测能不能取到 cache_read。验出来:**能**——invoke 路径自己把 usage_metadata 带回来了(与 C3-1 手动 `.stream()` 需要 stream_usage 不同),不用补任何东西。`response_metadata.token_usage` 仍空(C3-1 结论在真 harness 上成立)。先钉死路径再接观测,避免在错的取数位置上白写。

### 3. 抵制蔓延:抖动实验单独探针,不塞 run_eval

Step 3 的前缀抖动对照另起 `probe_prefix_jitter.py`,不给 run_eval 加 env-var toggle。理由同 C3-1 把探针和 runner 分开:run_eval 是回归仪器,保持干净;一次性机制实验用独立探针。

## 关键代码

### 文件布局

```
run_eval.py               (改) +extract_cache_usage + run_one 记 cache + print_cache_report
verify_harness_usage.py   (新) Step 0: 验真 harness 透不透 cache_read
probe_prefix_jitter.py    (新) Step 3: 前缀抖动反模式对照
```

### extract_cache_usage(逐 AIMessage 收命中)

```python
def extract_cache_usage(messages: list) -> dict:
    per_call, total_in, total_hit = [], 0, 0
    for m in messages:
        if isinstance(m, AIMessage):
            um = getattr(m, "usage_metadata", None) or {}
            in_tok = um.get("input_tokens") or 0
            hit = (um.get("input_token_details") or {}).get("cache_read") or 0
            per_call.append({"input_tokens": in_tok, "cache_read": hit})
            total_in += in_tok; total_hit += hit
    return {"cache_input_tokens": total_in, "cache_read_tokens": total_hit,
            "cache_hit_rate": round(total_hit/total_in, 3) if total_in else None,
            "cache_per_call": per_call}
```

纯观测,在 ainvoke 返回后才跑,**按构造对 agent 行为透明**(verdict 形状与既有 baseline 一致 = 单一变量守住)。

## 结果

### Step 2 · 全 dataset 命中模式(4 个发现)

- **F1 · 工具前缀每任务 call#1 必命中 512**。16 次 run 第一个调用全是 `512/52x`,512 = 8×64 块对齐。Step 0 的"工具前缀永久热"在全 dataset 坐实——这 512 是常驻免费缓存,不用 engineer,工具定义逐字不变就一直在。
- **F2 · 任务内 cache_read 按 64 块台阶式增长**。T3-01 最长:`512→512→768→1152`(1152=18×64)。对话 append-only 变长 → 早期轮次沉淀成稳定历史 → 更多 64 块进缓存。增长滞后约一步(call 2 还 512、call 3 才跳)= "cache construction takes seconds"。
- **F3 · 这个 agent 天生极度 cache-friendly**。hit_rate 全程 0.835–0.977,因为输入被稳定工具前缀主导,per-turn 新增内容(user 问句/工具返回)占小头。T5-02 单调用 `512/524`=0.977。对工具重、笔记短、问句短的 agent,**cache 基本是白送的钱**。
- **F4 · call#1 零噪声,后续 call 有 run-to-run 噪声**。T2-01 三 repeat 的 call4:`768/640/640`——decode 非确定性让中间输出长度变、64 块边界落点和落盘时机跟着变。但 call#1 的 512 三次完全一致。**可设计依赖的是稳定前缀,任务内增量缓存带噪**(噪声地板纪律在 cache 上的递归)。

### Step 3 · 前缀抖动反模式(头条机制)

clean(`[user]`)vs jitter(前面塞每次变的时间戳 system 消息),单一变量只动前缀最前:

```
现在几点了?
  clean  call#1: 512/521   全序列=[(512,521),(512,576)]
  jitter call#1:   0/534   全序列=[(0,534),(512,589)]
```

- **call#1:512→0,前缀缓存被砍光**。易变时间戳排在整条序列最前(在工具定义之前)→ 它一变,从位置 0 往后全作废,工具前缀陪葬。
- **顺带实测解出 DeepSeek 组装顺序:system 在 tools 之前**。(0 命中证明:若 tools 在前,改 system 不会让工具前缀 miss。)→ 易变 system 是最毒的位置。
- **call#2 起完全恢复**(`512→640→768` 同 clean)。因为时间戳在**单次任务内恒定**:call#1 把 `[时间戳][tools][user]` 写进缓存(0 命中),call#2 起复用(512)。
- **所以真实代价是"跨对话"不是"永久砍"**:时间戳变化发生在不同对话之间 → 每个新对话的 call#1 冷启、丢掉那 512 免费缓存;对话内自己恢复。对短交互(1–2 次调用)尤其疼——缓存收益几乎全靠那第一次。**一句话:易变内容放最前不毁对话内缓存,但让每个新对话冷启。**

### Step 4 · provider 设计空间(只读对照)

同一机制(前缀 KV 复用、块粒度、prefix-exact)的三种暴露程度:

- **自动(DeepSeek/OpenAI/Gemini implicit)**:server 自动认前缀,杠杆只有 ordering。OpenAI 要 >1024 token 前缀、缓存按 50% 计;DeepSeek 命中便宜约一个量级。我们 Step 2/3 测的全是这层。
- **显式(Anthropic)**:手动 `cache_control` 断点(每请求最多 4 个),自己定缓存到哪、留多久;匹配 100% 逐字、对输出无影响。代价是写入溢价(5 分钟 TTL 1.25x、1 小时 2.0x)+ 管 TTL(5 分钟档读两次回本、1 小时档读三次)。这就是上一轮"system 中途变怎么办"的工具:断点切在稳定/易变边界。
- **裸 KV(vLLM/SGLang)**:cache 就是你 GPU 显存里的 K/V 张量,不是账单。vLLM 块级哈希(hash(前缀+本块)→ 全局哈希表 → 共享块指同一物理块;驱逐 ref_count==0 再 LRU);SGLang RadixAttention(radix 树 + LRU)。PagedAttention 把 KV cache 当 OS 分页内存(块=页、块表=页表)。**我们在 DeepSeek 上看到的 64 块,就是这层定长 KV 块透过计费抽象露出来的同一个东西**;"工具前缀永久热"机制上=不释放引用计数仍在的块。

## 踩坑记录

### 坑 14 · 真 harness 的 invoke 路径比 .stream() 友好,usage 自带回来

- **现象**:common 的 model 是 `ChatDeepSeek(streaming=True)` 没设 stream_usage,本以为(照 C3-1 经验)真 harness 也取不到 cache_read,要补 stream_usage。
- **实测**:`app.ainvoke` → call_llm 的 `model.invoke()` 路径自己把 `usage_metadata`(含 cache_read)带回来了,无需任何改动。
- **根因推测**:C3-1 丢 vendor 字段是 `.stream()` 手动迭代聚合路径的属性;invoke 在内部聚合时保留了 usage_metadata。两条路径的 usage 契约不同。
- **教训**:**别把一条 IO 路径的 usage 行为照搬到另一条**。`.stream()` 和 `.invoke()`(即便底层都流式)的 usage 透出契约要各自验。与坑 9/坑 12 同根:同一个"兼容"标签下,不同执行路径各有暗礁。validate-first(Step 0)又一次省了瞎改。

### 坑 15(认知性)· TTL 默认值会被供应商悄悄改,缓存命中率无声归零

- **现象(他人案例,文档实证)**:2026-03-06 Anthropic 把默认 prompt cache TTL 从 1 小时降到 5 分钟,没显式设 ttl 的代码缓存命中率掉到接近零、全价重算;Claude Code 会话日志分析显示缓存创建成本涨 20–32%、订阅用户首次撞配额。
- **教训**:**缓存命中是一条会被 harness 外部变更悄悄打掉的信号**。这正是 eval-as-instrument 该盯的——持续 log cache_read 当回归指标,默认值/SDK/供应商一变,diff 立刻看得见。Step 1 接的观测就是这个用途。

## 认知修正

### 修正 1 · "agent 要不要在意 cache" 取决于 agent 形状,不是一刀切

这个 agent(工具重、内容短)hit_rate 0.84–0.98,cache 近乎白送;但同样的结论不能套到"长 user 输入主导、工具轻"的 agent 上——那种前缀占比小,cache 收益就小。**判断 cache 价值要先看输入里稳定前缀占多大比例**(F3)。

### 修正 2 · 前缀抖动的代价是"跨对话冷启"而非"永久失效"

开测前的粗预期是"前置易变内容毁掉缓存"。精确化:**它毁的是跨对话的前缀共享(每个新会话 call#1 冷启),对话内会自恢复**(因为抖动值在单会话内恒定)。代价大小 = 你的对话有多短多碎。

### 修正 3 · "system 是否在最前"被实测回答

C3-1 留的悬念(system vs tools 组装顺序)被 Step 3 的 0 命中解出:DeepSeek **system 在 tools 之前**。所以易变 system 是破坏缓存最彻底的位置。这条从"道理推测"升级成"实测结论"。

## 局限

1. **抖动只测了"前置 system"一种**。没测"工具集中途变""few-shot 顺序变"等其他前缀抖动来源,机制上同理(prefix-exact)但没各自实证。
2. **没量 cache 的成本/延迟实际收益**。Step 2 给的是命中 token 数,没换算成省了多少钱/多少 TTFT——C3-1 P2 已知 latency 在小 context 下淹在噪声里,cost 节省也没在真 harness 上结算。要量得接 DeepSeek 计费口径算账。
3. **provider 对照全是只读**。Anthropic 显式断点、vLLM/SGLang 裸 KV 都没真跑(无 Anthropic key、无 GPU)。断点写入惩罚、TTL 回本、RadixAttention 复用都是文档机制,没机器实证。
4. **F4 的任务内噪声没定量**。后续 call 的 cache_read 抖动幅度、是否纯 decode 长度噪声,需要单任务 repeat=N 跑分布才严格,本节是单次观察。

## C3-2 小结

eval-as-instrument 第二次兑现,且换了用途:C2 量"功能变没变",C3-2 量"agent 形状的 cache 特性 + harness 设计决策对命中的影响"。**同一把尺,从回归仪器扩成 cache 观测仪器**——靠的是 callback-free 顺着现有 extract_* 风格加一个提取器,零新基础设施。

贯穿纪律兑现:**validate-first**(Step 0 先验取数路径)、**单一变量**(观测纯事后、抖动只动前缀最前)、**抵制蔓延**(抖动实验独立探针不塞 runner)、**噪声地板纪律**(F4 识别任务内增量缓存带噪、call#1 才是可依赖信号)。

## 下一步:C3-3

进 context window 机制(C3 收尾节):window 是什么、cache 与 window 的关系、为什么 cache 让长 context 在经济上可行。按 C3/C6 划界**只讲机制不讲编排**(compaction 策略归 C6)。C3-3 完后整个 C3 收官,届时一并更新 CLAUDE.md 第 14 节。

## 相关文件

- [[CLAUDE]] — 项目档案 + 第五阶段规划
- [[session-18-mcp]] — C2(eval-as-instrument 首次跑通)
- [[session-19-kv-cache]] — C3-1(KV cache 机制 + 独立探针)
- `code/langgraph-poc/run_eval.py` — 改:+extract_cache_usage / run_one 记 cache / print_cache_report
- `code/langgraph-poc/verify_harness_usage.py` — Step 0:验真 harness 透 cache_read
- `code/langgraph-poc/probe_prefix_jitter.py` — Step 3:前缀抖动反模式对照
- `code/langgraph-poc/eval/results/baseline-2026-05-29.json` — 带 cache 字段的 baseline(覆盖了 session-18 同名,为超集)
