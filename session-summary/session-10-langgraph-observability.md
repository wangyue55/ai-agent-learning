---
date: 2026-05-21
type: reading-note
tags: [Agent, AI-learning, LangGraph, observability, callback, Langfuse, LangSmith, reasoning-models, production]
project: ai-agent-learning
status: active
---

# Session 10: LangGraph 可观测性(Observability)

> 阶段: 第三阶段(深耕一个框架) | 时长: ~1.5h | 日期: 2026-05-21

---

## 🎯 本节目标(回顾)

前三节让 agent 跑得好;本节让 agent **看得清**——production 里怎么知道它在干什么、哪里慢、哪里烧钱、哪里出错。

- [x] 理清 Observability vs Logging
- [x] 理清 Callback / LangSmith / Langfuse 三者关系
- [x] Demo 1+3: 自建 callback + Langfuse 接入(两个 callback 并存)
- [x] Demo 2: reasoning token 监控 + 工具使用模式对比
- [x] 修正认知: reasoning model 跳过工具是概率性的

---

## 💡 核心概念(8 条)

### 1. Observability ≠ Logging

| | 传统 Logging | Agent Observability |
|---|---|---|
| 关注 | error / 异常 | 多步工作流的完整轨迹 |
| 粒度 | 一行日志 | 一次 run = 一棵 trace 树 |
| 回答的问题 | "哪里报错了" | "为什么这么决策""哪步慢""花了多少 token" |

Agent 输出是**随机的**(stochastic)——同样输入两次结果可能不同。需要的不是"对/错",是看清每一步发生了什么。

### 2. 三层 Observability 方案

| 方案 | 是什么 | 适合 |
|---|---|---|
| **LangSmith** | LangChain 官方 SaaS,一行环境变量零代码 | LangChain 重度用户、快速起步 |
| **OpenTelemetry** | CNCF 行业标准,vendor-neutral | 公司有统一 observability 栈 |
| **自建 callback** | 自己写 BaseCallbackHandler | 完全可控、学习原理、无 SaaS 依赖 |

2026 现状: LangSmith 已原生支持 OTel 双向;agent telemetry 应汇入公司统一系统,不该是"观测孤岛"。

### 3. ⭐ Callback 是机制,LangSmith/Langfuse 是平台

```
你的 Agent 运行
   ↓ 每个事件触发
Callback 机制(LangChain 内置)  ← 机制层: 数据源头
   ↓ 数据流向哪里取决于注册了什么 handler
┌──────────┬─────────────┬────────────┬──────────────┐
自建 handler  LangSmith    Langfuse    OTel exporter  ← 平台层
```

**关键认知**:
- Callback 是 LangChain 内置的事件钩子系统,**本身不存储/不展示/不分析**
- LangSmith / Langfuse 不过是"**别人写好的 callback handler + dashboard**"
- LangChain 文档原话: "LangSmith is built on LangChain's callback system; you're just not writing the callbacks yourself."

| | Callback | LangSmith | Langfuse |
|---|---|---|---|
| 层次 | 机制 | 平台 | 平台 |
| 谁做的 | LangChain 内置 | LangChain 官方 | 独立开源 |
| 要写代码 | 要(自己实现) | 不要(一行环境变量) | 少量 |
| 数据存哪 | 你决定 | LangChain 服务器 | 你决定(可自部署) |
| 绑定 LangChain | 是 | 是(最深) | 否(跨框架) |

**Java 类比**: Callback 像 Spring 的 HandlerInterceptor / Servlet Filter——是扩展点,不是监控产品。

### 4. `config["callbacks"]` 是 list —— 多 callback 并存

```python
config={"callbacks": [my_handler, langfuse_handler]}
#                      自己写的     Langfuse 官方写的
```

一份运行数据同时流向多个 callback。这直接证明"Langfuse 不过是多挂一个 handler"。

### 5. ⭐ Observability 是旁路,不是主路

production 原则: tracing SaaS(Langfuse/LangSmith)挂了,**agent 本身必须照常工作**。

**反面教材(本节踩的坑)**: `langfuse.auth_check()` 是硬调用,失败就抛异常带崩主程序。
**正确做法**: Langfuse 初始化包 try/except,连不上就跳过,只用自建 callback。

```python
callbacks = [obs_handler]   # 自建 callback 一定挂载
try:
    _lf = get_client()
    if _lf.auth_check():
        callbacks.append(LangfuseHandler())
except Exception:
    pass  # 连不上就跳过,主程序照常
```

### 6. 延迟瓶颈是 LLM,不是工具(实测数据)

本节实测"AI Agent 设计原则字数"任务:
```
4 次 LLM 调用: 1.44 + 1.18 + 1.53 + 1.42 ≈ 5.6 秒
3 次工具调用: 0.003 + 0.001 + 0.001 ≈ 0.005 秒
```

LLM 占 99.9% 时间。**优化延迟 = 优化 LLM round-trip 数**(减少轮数 / 并行工具 / 流式)。

### 7. input token 单调增长 —— 这是钱

实测每次 LLM 调用的 input token: `528 → 600 → 692 → 777`,**每轮递增**。

原因: 每轮 LLM 调用都要把累积的 messages 历史重新发一遍(Session 8 的"context 每次重传")。`input=2597, output=231`——input 是 output 的 11 倍。

**意义**: 长对话里 input token 滚雪球,**prompt caching 命中是成本优化的关键**。这张 token 表就是成本分析的起点。

### 8. ⭐ Agent 行为是概率性的 —— 不能测一次下结论

Demo 2 的意外发现: Session 5 在 Mastra+v4-pro 上看到"reasoning model 跳过 count_words 自己数";本节 LangGraph+deepseek-reasoner **老老实实调了 3 个工具,没跳过**。

**认知修正**:
> reasoning model 跳过工具**不是确定性规律**,是**概率性行为**——受 model 版本、prompt、任务、温度影响。

**这恰好证明了 observability 的必要性**:
- 如果行为是确定性的 → 测一次就知道,不需要监控
- 但它是概率性的 → 单次观察会误导,只有**统计**才可靠

production 里要监控的不是"这次跳没跳",是"**最近 1000 次 run 里工具调用次数的分布**"。某天分布突然左移(工具调用变少)才是该警觉的信号。

---

## 🔧 关键代码

### Demo 1+3: 自建 callback + Langfuse 并存

```python
import time
from langchain_core.callbacks import BaseCallbackHandler


class ObservabilityHandler(BaseCallbackHandler):
    """自建可观测性 callback —— 采集耗时 / token / 错误"""

    def __init__(self):
        self.llm_starts = {}
        self.tool_starts = {}
        self.total_tokens = {"input": 0, "output": 0, "total": 0}
        self.tool_timings = []
        self.llm_call_count = 0
        self.errors = []

    def on_llm_start(self, serialized, prompts, *, run_id, **kwargs):
        self.llm_starts[run_id] = time.time()
        self.llm_call_count += 1

    def on_llm_end(self, response, *, run_id, **kwargs):
        duration = time.time() - self.llm_starts.pop(run_id, time.time())
        # 提取 token usage (兼容多种位置)
        usage = {}
        if response.llm_output:
            usage = (response.llm_output.get("token_usage")
                     or response.llm_output.get("usage") or {})
        if not usage and response.generations:
            gen = response.generations[0][0]
            if hasattr(gen, "message") and getattr(gen.message, "usage_metadata", None):
                um = gen.message.usage_metadata
                usage = {
                    "prompt_tokens": um.get("input_tokens", 0),
                    "completion_tokens": um.get("output_tokens", 0),
                    "total_tokens": um.get("total_tokens", 0),
                }
        inp = usage.get("prompt_tokens", 0)
        out = usage.get("completion_tokens", 0)
        self.total_tokens["input"] += inp
        self.total_tokens["output"] += out
        self.total_tokens["total"] += usage.get("total_tokens", inp + out)
        print(f"  🧠 [LLM] 耗时 {duration:.2f}s | tokens: in={inp} out={out}")

    def on_tool_start(self, serialized, input_str, *, run_id, **kwargs):
        name = serialized.get("name", "unknown")
        self.tool_starts[run_id] = (name, time.time())

    def on_tool_end(self, output, *, run_id, **kwargs):
        name, start = self.tool_starts.pop(run_id, ("unknown", time.time()))
        self.tool_timings.append((name, time.time() - start))

    def on_tool_error(self, error, *, run_id, **kwargs):
        name, _ = self.tool_starts.pop(run_id, ("unknown", time.time()))
        self.errors.append((name, str(error)))
```

主程序 —— Langfuse 优雅降级:

```python
from langfuse.langchain import CallbackHandler as LangfuseHandler
from langfuse import get_client

async def main():
    obs_handler = ObservabilityHandler()
    callbacks = [obs_handler]   # 自建 callback 一定挂载

    # Langfuse 可选化 —— 连不上不阻塞主程序
    langfuse = None
    try:
        _lf = get_client()
        if _lf.auth_check():
            callbacks.append(LangfuseHandler())
            langfuse = _lf
    except Exception as e:
        print(f"⚠️ Langfuse 不可用 ({type(e).__name__})")

    result = await app.ainvoke(
        {"messages": [...]},
        config={"callbacks": callbacks},   # ⭐ 两个 callback 并列
    )
    obs_handler.print_summary()
    if langfuse:
        langfuse.flush()   # 确保 trace 上传
```

### Demo 2: reasoning token 监控 + 工具使用对比

```python
class ReasoningHandler(BaseCallbackHandler):
    def on_llm_end(self, response, *, run_id, **kwargs):
        # ... 基础 token
        reasoning = 0
        if response.generations:
            gen = response.generations[0][0]
            msg = getattr(gen, "message", None)
            if msg:
                um = getattr(msg, "usage_metadata", None) or {}
                details = um.get("output_token_details", {}) or {}
                reasoning = details.get("reasoning", 0)
                # 记录 model 申请的工具
                for tc in getattr(msg, "tool_calls", None) or []:
                    self.tools_requested.append(tc["name"])
        # 兜底: llm_output 原始 usage
        if not reasoning and response.llm_output:
            usage = response.llm_output.get("token_usage", {}) or {}
            cd = usage.get("completion_tokens_details", {}) or {}
            reasoning = cd.get("reasoning_tokens", 0)
        self.reasoning_tokens += reasoning


def build_app(model_name: str):
    """参数化构建 graph —— model 可切换"""
    model = ChatDeepSeek(model=model_name)
    # ... bind_tools + StateGraph
    return app
```

跑对比:
```bash
uv run python agent_obs_reasoning.py deepseek-chat       # reasoning=0
uv run python agent_obs_reasoning.py deepseek-reasoner   # reasoning>0
```

---

## 🌟 实测对比结果(Demo 2)

| 维度 | deepseek-chat | deepseek-reasoner |
|---|---|---|
| reasoning token | 0(非推理模型) | >0 |
| 工具调用链 | search → read → count(3 个) | search → read → count(3 个) |
| LLM 调用次数 | 4 | 4 |

**关键发现**:
1. reasoner 这次**没跳过工具**——跟 Session 5 不同 → reasoning model 跳工具是**概率性**的
2. reasoning token 只有 reasoner model 有 → callback 抓取成功
3. **deepseek-reasoner + LangGraph 工具调用跑通了** → Session 6 担心的兼容性问题没出现

---

## 🚧 踩坑记录

### 坑 1: Langfuse 环境变量名是 LANGFUSE_HOST,不是 LANGFUSE_BASE_URL

- **现象**: 配了 `LANGFUSE_BASE_URL` 但 SDK 读不到
- **修复**: `.env` 用 `LANGFUSE_HOST=https://us.cloud.langfuse.com`

### 坑 2: ⭐ Langfuse SSL 握手超时 —— 代理问题

- **现象**: `httpx.ConnectTimeout: _ssl.c:993: handshake operation timed out`
- **诊断**: `curl` 直连返回 `HTTP/2 200`(服务器可达),但 Python 报错。traceback 里有 `http_proxy.py` → Python httpx 走了代理,代理对 Langfuse 域名超时
- **根因**: 环境设了 `HTTPS_PROXY`,httpx 默认读环境变量代理。代理是为别的服务设的,反而挡住了本能直连的 Langfuse
- **修复**: `.env` 加 `NO_PROXY=us.cloud.langfuse.com`,让 Langfuse 域名绕过代理直连
- **教训**: 企业网络环境里 SaaS 接入经常撞代理。`HTTP_PROXY` / `HTTPS_PROXY` / `NO_PROXY` 是运维常识(等价于 JVM 的 `-Dhttp.proxyHost` + `-Dhttp.nonProxyHosts`)

### 坑 3: ⭐ observability 工具不该阻塞主程序

- **现象**: `langfuse.auth_check()` 是硬调用,网络失败时抛异常把整个 agent 带崩
- **修复**: Langfuse 初始化包 try/except,连不上跳过,只用自建 callback
- **教训**: **Observability 是旁路不是主路**。tracing SaaS 挂了,agent 必须照常工作。`NO_PROXY` 修复 + 优雅降级两个叠加才是 production 级——能连就用,连不上不崩

### 坑 4(认知修正): reasoning model 跳工具是概率性的

- **现象**: Session 5/6 总结说"reasoning model 跳过工具",本节 deepseek-reasoner 却老实调了 3 个工具
- **修正**: 不是确定性规律,是概率性行为。受 model 版本/prompt/任务/温度影响
- **教训**: agent 行为是 stochastic 的,**单次观察会误导,要看统计分布**——这恰好证明 observability 的必要性

---

## 🆚 跟其他框架的 observability 对比

| 维度 | LangGraph | OpenAI Agents SDK | Mastra | Pydantic AI |
|---|---|---|---|---|
| 内置 tracing | callback 机制 | 默认 OpenAI dashboard | 本地 Studio | Logfire(OTel) |
| 自建采集 | ✅ BaseCallbackHandler | 部分 | callback | OTel span |
| 第三方平台 | LangSmith/Langfuse/OTel | LangSmith/OTel | 多种 | Logfire/OTel |
| reasoning token 暴露 | usage_metadata(要手动取) | usage 里 | ✅ 直接 | ✅ 一等公民 |

LangGraph 的 callback 机制是开放的——接 LangSmith / Langfuse / OTel / 自建,都是"多挂一个 handler"。

---

## 📋 数据洞察方法论(本节可复用的分析套路)

production agent 上线后,从 trace 数据问这三类问题:

| 问题 | 看什么指标 | 优化方向 |
|---|---|---|
| 哪里慢? | 每个 node/tool 耗时 | LLM round-trip 数(并行/流式/减少轮数) |
| 哪里烧钱? | input/output/reasoning/cached token | prompt caching、精简 prompt、reasoning_effort |
| 哪里不稳? | 错误率、工具失败率、行为分布 | 重试、fallback、HITL |

---

## 📋 下一步预告

**Session 11: LangGraph 部署(第三阶段收尾)**

- 把知识管理 agent 部署成可访问的服务
- LangGraph Platform vs 自建 FastAPI 服务
- production 配置: 环境变量、PostgresSaver、并发
- **压轴 demo**: reasoning model + fallback + 工具跳过监控(把 Session 5/6/8/10 的认知串起来)
- 第三阶段收尾后 → 第四阶段(Claude Code / OpenCode 源码分析)

---

## 相关文件

- [[CLAUDE]] — 学习项目总指令
- [[session-9-langgraph-hitl]] — 上一节(HITL)
- [[session-11-langgraph-deployment]] — 下一节(占位)
- 代码产出:
  - `code/langgraph-poc/agent_observability.py`(Demo 1+3: 自建 callback + Langfuse)
  - `code/langgraph-poc/agent_obs_reasoning.py`(Demo 2: reasoning 监控 + 工具对比)
