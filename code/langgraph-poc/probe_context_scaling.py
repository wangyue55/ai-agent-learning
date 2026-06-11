"""C3-3 · context window 观测: 三条随 context 长度变化的曲线。

直连 model(不走 app, 单一变量, 精确控制注入长度)。设计成"长稳定前缀 + 短变化后缀":
每个长度档跑两次(冷 / 热), 看长前缀首次全 miss、第二次几乎满命中 ——
把"prompt caching 让长 context 经济可行"从道理变成数。

三条曲线 ↔ 三个机制点:
  1. input_tokens 随注入线性涨        → context 占用是真金白银, window 不免费
  2. cache_read 冷≈0 / 热≈前缀        → 长稳定前缀首次烧全价 prefill, 之后近乎白嫖
  3. 延迟 vs 长度                      → C3-1 P2 教训: 中小尺度淹在噪声里, 诚实标注

跑法: 在 code/langgraph-poc/ 下
    uv run python probe_context_scaling.py
成本: len(LEVELS)×2 次调用, 冷调用按档位长度计 miss token, 合计低, 可忽略。
"""

import statistics
import time
import uuid

from dotenv import load_dotenv
from langchain_deepseek import ChatDeepSeek

load_dotenv()

MODEL = "deepseek-chat"
LEVELS = [500, 1000, 2000, 4000, 8000]  # 目标稳定前缀 token 量级(近似)
N_LATENCY = 3                            # 每档冷调用重复几次取延迟中位(压噪)
WARM_DELAY_S = 4

# 一段约 ~80 token 的稳定中文块, 重复堆到目标长度(内容固定, 只为撑长度)
BLOCK = (
    "这是一段用于填充上下文窗口的稳定文本, 内容在所有档位之间完全一致, "
    "因此可以作为可缓存的前缀来观测 prompt caching 随 context 长度的行为。"
)
TOK_PER_BLOCK = 80  # 粗估, 实测以返回的 input_tokens 为准


def build_prefix(nonce: str, target_tokens: int) -> str:
    """nonce 放最前保证冷档是真冷; 重复 BLOCK 堆到目标长度。"""
    reps = max(1, target_tokens // TOK_PER_BLOCK)
    return f"[nonce:{nonce}]\n" + (BLOCK + "\n") * reps


def one_call(llm, messages):
    """返回 (ttft, total, cache_read, input_tokens)。流式取 TTFT, usage 走标准字段。"""
    t0 = time.perf_counter()
    ttft, full = None, None
    for ch in llm.stream(messages):
        if ttft is None:
            ttft = time.perf_counter() - t0
        full = ch if full is None else full + ch
    total = time.perf_counter() - t0
    um = getattr(full, "usage_metadata", None) or {}
    cache_read = (um.get("input_token_details") or {}).get("cache_read") or 0
    return ttft, total, cache_read, um.get("input_tokens") or 0


def main():
    llm = ChatDeepSeek(model=MODEL, streaming=True, stream_usage=True, max_tokens=8)
    print(f"model={MODEL}  levels={LEVELS}  N_latency={N_LATENCY}\n")
    print(f"{'target':>7} | {'input_tok':>9} | {'cold_hit':>8} | {'warm_hit':>8} | "
          f"{'warm_rate':>9} | {'cold_ttft_med':>13} | {'warm_ttft':>9}")
    print("-" * 78)

    rows = []
    for target in LEVELS:
        nonce = uuid.uuid4().hex[:12]
        msgs = [
            {"role": "system", "content": build_prefix(nonce, target)},
            {"role": "user", "content": "只回一个字: 好"},
        ]

        # 冷: 重复 N 次取延迟中位; 第一次同时记 cache_read/input(应≈0 命中)
        cold_ttfts = []
        cold_hit = cold_in = None
        for k in range(N_LATENCY):
            ttft, _, c_hit, c_in = one_call(llm, msgs)
            cold_ttfts.append(ttft)
            if k == 0:
                cold_hit, cold_in = c_hit, c_in
            # 注: 第 2 次起其实已经热了, 仅用于延迟样本; cache_read 只取第一次当"冷"

        # 重新换 nonce 做"干净冷→热"对照, 避免上面 N 次已经把前缀焐热
        nonce2 = uuid.uuid4().hex[:12]
        msgs2 = [
            {"role": "system", "content": build_prefix(nonce2, target)},
            {"role": "user", "content": "只回一个字: 好"},
        ]
        ttft_c, _, hit_c, in_c = one_call(llm, msgs2)   # 真冷
        time.sleep(WARM_DELAY_S)
        ttft_w, _, hit_w, in_w = one_call(llm, msgs2)   # 热

        warm_rate = round(hit_w / in_w, 3) if in_w else None
        cold_ttft_med = round(statistics.median(cold_ttfts), 3)
        rows.append({
            "target": target, "input_tokens": in_c,
            "cold_hit": hit_c, "warm_hit": hit_w, "warm_rate": warm_rate,
            "cold_ttft_med": cold_ttft_med, "warm_ttft": round(ttft_w, 3),
        })
        print(f"{target:>7} | {in_c:>9} | {hit_c:>8} | {hit_w:>8} | "
              f"{str(warm_rate):>9} | {cold_ttft_med:>13} | {round(ttft_w, 3):>9}")

    print("\n判读:")
    print("  1. input_tokens 随 target 线性涨 → context 占用是真金白银")
    print("  2. cold_hit≈0 而 warm_hit≈input → 长稳定前缀首次全价、第二次近乎白嫖(经济性)")
    print("  3. cold_ttft 随长度若单调上升则 prefill 主导显形; 若被噪声淹则如实说(C3-1 P2)")


if __name__ == "__main__":
    main()
