"""C6-1a · Context 编排:前缀稳定性 -> KV cache 命中探针 · session-26 (C6)

兑现 C5-2 Finding 4 留的修法:worker 稳定人设进前缀、变动 task 进后缀,
同一 worker 多次调用共享前缀 -> 跨调用复用 prefix cache,救 multi-agent 的 0.74。

单一变量(接 C3 "直连 model 不走 graph"):被测前缀 = agent_multi 真 worker 的前缀
(SEARCHER_SYS 人设 + bind_tools 的工具定义),不 padded、不合成,保真。
唯一变量 = 该前缀放在 SYS 顶(STABLE,= 现行 build_worker)还是被 task 顶掉(JITTER,反模式)。

两臂:
  STABLE  : [SYS(=SEARCHER_SYS), HumanMessage(task_i)],task 逐次不同(后缀变、前缀稳)
            预测:call-1 冷(cache_read≈0,写缓存);call-2+ 热(cache_read≈前缀 token 数,只 task 后缀 miss)
  JITTER  : 把逐次不同的 task 前置进 SYS 顶([本次任务:task_i]\n + SEARCHER_SYS),人为抖前缀
            预测:每次 call 前缀早位就变 -> cache_read≈0,永远冷(= C3 prefix-jitter 反模式)

量法(复用 probe_cache_latency.py 骨架 + 坑 12/14):
  worker 真实路径 = streaming=True 的 model.bind_tools(...).ainvoke()。
  cache_read 读 usage_metadata.input_token_details.cache_read;
  但 call-1【先 dump 两处 raw usage 验明字段在不在这条 ainvoke 路径上】(坑 14:每条 IO 路径各自验),
  同时看 response_metadata.token_usage 的 vendor prompt_cache_hit_tokens(坑 12)。
  只测【单次前向】(一次 ainvoke = 一次 prefill = 一次 cache 量),不跑 agent loop、不执行工具
  —— 输出是不是 tool_call 无所谓,只看输入侧 prefill 的 cache。

诚实标注(C3 风险):DeepSeek 自动 caching 有最小缓存块门槛(按 64 token 计)。
  SEARCHER_SYS+工具若太短不过门槛,STABLE 臂 cache_read 也可能为 0
  —— 那是"前缀没过门槛",不是"修法无效"。故每次都打印 input_tokens:先看前缀规模,再判 cache_read。

放置: code/langgraph-poc/probe_prefix_cache.py  (与 agent_multi.py / common.py 同目录,才 import 得到)
跑法: 在该目录、同 .env 下
    uv run python probe_prefix_cache.py
成本: 2 臂 × 5 次 deepseek-chat 调用,短输出,可忽略。
"""

import asyncio
import uuid

from langchain_core.messages import SystemMessage, HumanMessage

from common import model, list_notes, search_notes, get_current_time
from agent_multi import SEARCHER_SYS

WARM_DELAY_S = 4   # DeepSeek doc: 缓存落盘需数秒;call-1 写、等它落盘再让 call-2+ 读

# searcher 的工具子集,与 agent_multi.build_worker(searcher) 完全一致(保真前缀)
SEARCHER_TOOLS = [list_notes, search_notes, get_current_time]
searcher_model = model.bind_tools(SEARCHER_TOOLS)

# 一串合法的 searcher 子任务:人设(前缀)不变,task(后缀)逐次不同
TASKS = [
    "列出所有笔记的标题。",
    "搜索包含关键词「Agent」的笔记。",
    "查一下当前时间。",
    "搜索包含关键词「设计原则」的笔记。",
    "列出所有笔记标题,并告诉我一共有几篇。",
]


def stable_messages(run_nonce: str, task: str):
    """STABLE:人设进前缀(SYS 顶)、task 进后缀(HumanMessage)。
    run_nonce 放 SYS 最前、整轮所有 call 共用同一个 -> 本轮前缀稳定可命中、
    跨轮 nonce 变 -> 每轮 call-1 是真冷。nonce 是测量脚手架(保真冷),不动 SYS<->task 的布局。"""
    sys = f"[run:{run_nonce}]\n{SEARCHER_SYS}"
    return [SystemMessage(content=sys), HumanMessage(content=task)]


def jitter_messages(run_nonce: str, task: str):
    """JITTER(反模式):把逐次不同的 task 前置进 SYS 顶,顶掉稳定人设。
    前缀早位每 call 都变 -> 可缓存区只剩 nonce 那几个 token -> cache 无从复用。"""
    sys = f"[run:{run_nonce}]\n[本次任务:{task}]\n{SEARCHER_SYS}"
    return [SystemMessage(content=sys), HumanMessage(content="请按上面的任务执行。")]


async def measure(messages, dump_raw=False):
    """走 worker 真实路径:streaming=True model 的 ainvoke。
    返回 (input_tokens, cache_read, vendor_hit)。dump_raw=True 时打印两处原始 usage 验字段(坑 12/14)。"""
    resp = await searcher_model.ainvoke(messages)
    um = getattr(resp, "usage_metadata", None) or {}
    rm = (getattr(resp, "response_metadata", None) or {}).get("token_usage", {}) or {}
    cache_read = (um.get("input_token_details") or {}).get("cache_read")
    vendor_hit = rm.get("prompt_cache_hit_tokens")
    if dump_raw:
        print("  [验字段] usage_metadata    :", um)
        print("  [验字段] response_metadata :", rm)
    return um.get("input_tokens"), cache_read, vendor_hit


async def run_arm(name, build_fn):
    print("\n" + "=" * 64)
    print(f"ARM · {name}")
    print("=" * 64)
    run_nonce = uuid.uuid4().hex[:12]

    # call-1:冷,写缓存。第一次顺便 dump raw 验字段落点
    in_tok, cr, vh = await measure(build_fn(run_nonce, TASKS[0]), dump_raw=True)
    print(f"  [1] cold  input_tokens={in_tok}  cache_read={cr}  vendor_hit={vh}")

    print(f"  ...等 {WARM_DELAY_S}s 让缓存落盘...")
    await asyncio.sleep(WARM_DELAY_S)

    # call-2+:task 逐次不同(后缀变),前缀同 -> STABLE 应命中、JITTER 应不命中
    for i, task in enumerate(TASKS[1:], start=2):
        in_tok, cr, vh = await measure(build_fn(run_nonce, task))
        rate = (cr / in_tok) if (cr and in_tok) else 0.0
        print(f"  [{i}] warm  input_tokens={in_tok}  cache_read={cr}  "
              f"hit_rate={rate:.0%}  vendor_hit={vh}")


async def amain():
    print("C6-1a 前缀稳定性 cache 探针 · model=deepseek-chat · 被测前缀=真 searcher 人设+工具")
    await run_arm("STABLE(现行布局:人设前缀 / task 后缀)", stable_messages)
    await run_arm("JITTER(反模式:task 顶进前缀)", jitter_messages)
    print("\n" + "=" * 64)
    print("把以上全部输出贴回对话。判读:")
    print("  STABLE  call-2+ cache_read 跳到≈前缀 token 数 -> 修法成立(前缀稳->跨调用复用)")
    print("  JITTER  全程 cache_read≈0                    -> 反模式坐实(抖前缀->永远冷)")
    print("  若 STABLE 也≈0:先看 input_tokens —— 前缀可能没过 DeepSeek 缓存块门槛,非修法无效")
    print("=" * 64)


if __name__ == "__main__":
    asyncio.run(amain())
