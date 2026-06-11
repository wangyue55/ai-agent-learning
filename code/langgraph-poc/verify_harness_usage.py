"""C3-2 · Step 0 · 验真 harness 透不透 cache_read(validate-first)。

C3-1 局限 3 留的尾巴: run_eval 走 app.ainvoke, model 是 common.py 的
ChatDeepSeek(streaming=True) 但没设 stream_usage=True。这条路径下, 返回的
AIMessage 还带不带 usage_metadata.cache_read? 这是 callback-free 取数的前提。

跑法: 在 code/langgraph-poc/ 下
    uv run python verify_harness_usage.py
成本: 2 次多步任务, 可忽略。
"""

import asyncio

from dotenv import load_dotenv

load_dotenv()  # 显式; 导入 common 时也会跑, 这里 belt-and-suspenders

from langchain_core.messages import AIMessage
from agent_graph import app  # 真 harness: app + common.py 的 model(streaming=True, 无 stream_usage)

PROMPT = "AI Agent 设计原则那篇笔记有多少字?"  # T2-01, 多步: read_note → count_words
RECURSION_LIMIT = 50


async def run_once(label: str):
    result = await app.ainvoke(
        {"messages": [{"role": "user", "content": PROMPT}]},
        {"recursion_limit": RECURSION_LIMIT},
    )
    msgs = result["messages"]
    print(f"\n===== {label} =====")
    ai_idx = 0
    for m in msgs:
        if isinstance(m, AIMessage):
            ai_idx += 1
            um = getattr(m, "usage_metadata", None)
            raw = (getattr(m, "response_metadata", None) or {}).get("token_usage", {})
            cache_read = (um.get("input_token_details") or {}).get("cache_read") if um else None
            print(f"  AIMessage #{ai_idx}:")
            print(f"    usage_metadata               = {um}")
            print(f"    -> cache_read                = {cache_read}")
            print(f"    response_metadata.token_usage = {raw}")


async def main():
    await run_once("RUN A (冷)")
    print("\n  ...等 4s 让工具前缀落盘...")
    await asyncio.sleep(4)
    await run_once("RUN B (再跑同任务, 工具前缀应命中)")
    print("\n判读:")
    print("  - usage_metadata 非 None 且含 cache_read → callback-free 可行, 进 Step 1")
    print("  - 全 None / 无 cache_read → 真 harness 没透 usage, 需补 stream_usage(Step 1 处理)")
    print("  - RUN B 首个 AIMessage cache_read > 0 → 工具前缀跨任务命中, 预览 Step 2")


if __name__ == "__main__":
    asyncio.run(main())
