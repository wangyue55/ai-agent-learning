"""C3-1 旁支 · 隔离验证 streaming 是否真在流式 + 定位 raw usage 为何为空。

验两件事:
  (a) chunk 数量 >> 1 且分散到达 → 真流式(不是单次阻塞伪装)
  (b) 末个 chunk 的原始 response_metadata 里有没有 token_usage
      → 有: 是我聚合时弄丢的(脚本问题)
      → 没有: 是 LangChain 流式本身就不填(机制属性, 非脚本问题)

跑法: 在 code/langgraph-poc/ 下
    uv run python verify_streaming.py
"""

import time

from dotenv import load_dotenv
from langchain_deepseek import ChatDeepSeek

load_dotenv()

llm = ChatDeepSeek(model="deepseek-chat", streaming=True, stream_usage=True)
msgs = [{"role": "user", "content": "用三句话解释什么是 KV cache。"}]

t0 = time.perf_counter()
chunks = []
stamps = []
full = None
for ch in llm.stream(msgs):
    stamps.append(round(time.perf_counter() - t0, 3))
    chunks.append(ch)
    full = ch if full is None else full + ch
total = round(time.perf_counter() - t0, 3)

print(f"chunk 数量          : {len(chunks)}   (>>1 且分散到达 = 真流式)")
print(f"前 8 个 chunk 到达秒 : {stamps[:8]}")
print(f"TTFT / total        : {stamps[0] if stamps else None} / {total}")
print()
print("末个 chunk 原始 response_metadata :", chunks[-1].response_metadata if chunks else None)
print("聚合后 response_metadata          :", full.response_metadata if full else None)
print("聚合后 usage_metadata             :", full.usage_metadata if full else None)
