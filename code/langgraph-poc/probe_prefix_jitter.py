"""C3-2 · Step 3 · 前缀抖动对照: 把"易变内容放最前"这个反模式亲手做出来,
看工具前缀那 512 的命中塌不塌。

clean : app.ainvoke({"messages":[user]})              ← 现状, 前缀=工具定义(永久热)
jitter: 前面塞一条每次变化的 system(时间戳), 再跑同任务  ← 单一变量只动前缀最前

读 call #1 的 cache_read:
  - jitter 远低于 clean(→≈0) → 前置易变内容砍掉工具前缀缓存(铁律得证)
  - jitter 仍≈512           → DeepSeek 把 tools 排在 system 之前, 工具缓存幸存(也是发现)

跑法: 在 code/langgraph-poc/ 下
    uv run python probe_prefix_jitter.py
成本: 几次任务, 可忽略。
"""

import asyncio
import time

from dotenv import load_dotenv

load_dotenv()

from langchain_core.messages import AIMessage
from agent_graph import app

RECURSION_LIMIT = 50
PROMPTS = [
    "现在几点了?",
    "AI Agent 设计原则那篇笔记有多少字?",
]


def call_seq(msgs):
    """逐 AIMessage 的 (cache_read, input_tokens) 列表。"""
    seq = []
    for m in msgs:
        if isinstance(m, AIMessage):
            um = getattr(m, "usage_metadata", None) or {}
            cache_read = (um.get("input_token_details") or {}).get("cache_read") or 0
            seq.append((cache_read, um.get("input_tokens") or 0))
    return seq


async def run(messages):
    result = await app.ainvoke(
        {"messages": messages},
        {"recursion_limit": RECURSION_LIMIT},
    )
    return call_seq(result["messages"])


async def main():
    for prompt in PROMPTS:
        print("\n" + "=" * 64)
        print(f"PROMPT: {prompt}")
        print("=" * 64)

        clean = await run([{"role": "user", "content": prompt}])
        await asyncio.sleep(2)
        jitter = await run([
            {"role": "system", "content": f"当前时间戳 {time.time()}"},
            {"role": "user", "content": prompt},
        ])

        c1_clean = clean[0] if clean else (None, None)
        c1_jit = jitter[0] if jitter else (None, None)
        print(f"  clean  call#1: cache_read={c1_clean[0]}/{c1_clean[1]}   全序列={clean}")
        print(f"  jitter call#1: cache_read={c1_jit[0]}/{c1_jit[1]}   全序列={jitter}")

    print("\n判读:")
    print("  jitter call#1 cache_read 远低于 clean(→≈0) → 前置易变内容砍掉工具前缀缓存")
    print("  jitter call#1 仍≈512 → DeepSeek 把 tools 排在 system 之前, 工具缓存幸存")


if __name__ == "__main__":
    asyncio.run(main())
