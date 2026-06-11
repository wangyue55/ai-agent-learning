"""C3-1 · A 补完: 让 prefill 省时超过延迟噪声地板, 把 P2(cache→TTFT 下降)测出来。

上次失败的原因: 2K token 的 prefill 省时 < 网络抖动, 且 n=1。本次双管齐下:
  (1) 大前缀: prefix 拉到 ~2 万 token, 让 prefill 时间 >> 抖动(效应本身做大);
  (2) repeat=N + 配对: 每样本独立 nonce, 同前缀冷→热各一次, 收 N 对,
      看 (cold_ttft - warm_ttft) 的分布而非单点 (session-16 噪声地板纪律)。
收口: 流式取 TTFT(首 chunk 到达); max_tokens 压小, decode 不掺方差;
      命中数从 usage_metadata.input_token_details.cache_read 读(C3-1 结论)。

跑法: 在 code/langgraph-poc/ 下
    uv run python probe_cache_latency.py
成本: N×2 次调用, cold 各 ~2 万 miss token, 合计远低于 $0.05, 可忽略。
"""

import statistics
import time
import uuid

from dotenv import load_dotenv
from langchain_deepseek import ChatDeepSeek

load_dotenv()

MODEL = "deepseek-chat"
N = 5                 # 配对样本数
REPEAT_BLOCK = 100    # 稳定块重复次数 → 约 2 万 token 前缀(信号不够就调大)
WARM_DELAY_S = 4      # 冷→热之间等缓存落盘
MAX_TOKENS = 8        # 压小输出, 隔离 prefill 信号; 若此 kwarg 被拒, 删掉即可

STABLE_BLOCK = (
    "你是一个个人知识管理助手, 严格遵守固定工作准则: 先判断是否需要工具, 不臆测笔记; "
    "字数统计必须读原文再计数; 不存在的笔记明确拒答不编造; 相对日期只换算复述不安创建归属; "
    "多步任务按 list-read-count-compare 顺序推进。以上准则每次会话完全相同, 构成稳定前缀。"
)


def build_prefix(nonce: str) -> str:
    # nonce 放最前: 每个样本前缀第 0 位就不同 → cold 是真冷, 样本间不串缓存
    return f"[nonce:{nonce}]\n" + (STABLE_BLOCK + "\n") * REPEAT_BLOCK


def stream_ttft(llm, messages):
    """跑一次流式, 返回 (ttft, total, cache_read, input_tokens)。"""
    t0 = time.perf_counter()
    ttft = None
    full = None
    for ch in llm.stream(messages):
        if ttft is None:
            ttft = time.perf_counter() - t0
        full = ch if full is None else full + ch
    total = time.perf_counter() - t0
    um = getattr(full, "usage_metadata", None) or {}
    cache_read = (um.get("input_token_details") or {}).get("cache_read")
    return ttft, total, cache_read, um.get("input_tokens")


def main():
    llm = ChatDeepSeek(model=MODEL, streaming=True, stream_usage=True, max_tokens=MAX_TOKENS)

    print(f"model={MODEL}  N={N}  block×{REPEAT_BLOCK}  max_tokens={MAX_TOKENS}")
    print("逐样本: cold_ttft → warm_ttft (Δ, warm hit_rate)\n")

    cold_ttfts, warm_ttfts, deltas, warm_hit_rates = [], [], [], []
    prefix_tokens = None

    for i in range(N):
        nonce = uuid.uuid4().hex[:12]
        msgs = [
            {"role": "system", "content": build_prefix(nonce)},
            {"role": "user", "content": "只回一个字: 好"},
        ]
        c_ttft, _, _, c_in = stream_ttft(llm, msgs)
        time.sleep(WARM_DELAY_S)
        w_ttft, _, w_hit, w_in = stream_ttft(llm, msgs)

        prefix_tokens = prefix_tokens or c_in
        cold_ttfts.append(c_ttft)
        warm_ttfts.append(w_ttft)
        deltas.append(c_ttft - w_ttft)
        hr = (w_hit / w_in) if (w_hit and w_in) else 0.0
        warm_hit_rates.append(hr)
        print(f"  [{i + 1}] cold {c_ttft:.3f}s → warm {w_ttft:.3f}s  "
              f"(Δ={c_ttft - w_ttft:+.3f}s, warm hit_rate={hr:.0%})")

    def med(xs):
        return round(statistics.median(xs), 3)

    print(f"\n前缀规模 input_tokens ≈ {prefix_tokens}")
    print(f"cold  TTFT 中位 : {med(cold_ttfts)}s   {[round(x, 3) for x in cold_ttfts]}")
    print(f"warm  TTFT 中位 : {med(warm_ttfts)}s   {[round(x, 3) for x in warm_ttfts]}")
    print(f"配对 Δ 中位     : {med(deltas)}s   {[round(x, 3) for x in deltas]}")
    print(f"warm 命中率中位 : {med(warm_hit_rates)}")
    print("\n判读: warm 命中率应≈9 成(确认热调用真命中); "
          "Δ 中位明显 > 0 且 >> 单点抖动 → P2 成立。")


if __name__ == "__main__":
    main()
