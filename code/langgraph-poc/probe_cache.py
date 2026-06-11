"""C3-1 · KV cache 最小观测探针 · session-19 (C3)

目的: 直连 DeepSeek model(不走 graph / 不走 eval, 单一变量), 观测 prompt
前缀缓存机制本身。验四条预测:
  P1 · 热调用 cache_hit_tokens 从≈0 跳到 prompt_tokens 大部分(cache 真命中,
       并看清字段到底落在 usage_metadata 还是 response_metadata)
  P2 · 热调用 TTFT << 冷调用 TTFT(prefill 被跳过的直接证据)
  P3 · output(completion)行为不因 cache 改变(decode 不受影响)
  P4 · streaming=True 下 vendor cache 字段还透不透(机制撞代码的真问题)

放置: code/langgraph-poc/probe_cache.py
跑法: 在该目录、同 .env 环境下
    uv run python probe_cache.py
成本: 4 次 deepseek-chat 调用 + 短输出, 可忽略。
"""

import time
import uuid

from dotenv import load_dotenv
from langchain_deepseek import ChatDeepSeek

load_dotenv()  # session-17 教训: 不走 common.py 的脚本必须自己 load_dotenv

MODEL = "deepseek-chat"   # 与 harness 完全一致(单一变量)。注: 现映射 V4 Flash 非思考模式, 官方将废弃
WARM_DELAY_S = 4          # 冷→热之间等缓存落盘(DeepSeek doc: "cache construction takes seconds")


def build_long_prefix(nonce: str) -> str:
    """构造一段够长的稳定 prefix(~千 token 量级), 让命中明显、TTFT 差异可见。

    nonce 放最前: 不同 nonce → 前缀第 0 位就不同 → 两个 streaming 实验互不串缓存,
    且每次重跑脚本都是全新前缀, 保证"冷调用"是真冷。
    """
    head = f"[experiment-nonce:{nonce}]\n"
    block = (
        "你是一个个人知识管理助手, 基于用户的 Obsidian 笔记库提供问答、总结与链接发现能力。"
        "你必须严格遵守以下工作准则, 这些准则在每一次会话中都完全相同, 构成一段稳定的系统前缀, "
        "用于演示 KV cache 的前缀复用机制。准则如下: "
        "(1) 回答前先判断是否需要调用工具, 不臆测笔记内容; "
        "(2) 涉及字数统计时必须实际读取笔记原文再计数, 不凭印象估计; "
        "(3) 对不存在的笔记必须明确拒答, 不得编造内容或字数; "
        "(4) 对相对日期(如'上周三')只做换算复述, 不得给任何笔记安创建归属; "
        "(5) 多步任务按 list→read→count→compare 的顺序推进, 每步都有据可依。"
    )
    # 重复稳定 block 把前缀拉长到命中明显的量级(内容固定, 仅用于撑长度)
    return head + (block + "\n") * 12


def extract_cache(msg) -> dict:
    """从返回消息里挖 cache 数字。同时看两个位置, 暴露字段到底在哪。"""
    raw = (getattr(msg, "response_metadata", None) or {}).get("token_usage", {}) or {}
    std = getattr(msg, "usage_metadata", None) or {}
    prompt_tokens = raw.get("prompt_tokens")
    hit = raw.get("prompt_cache_hit_tokens")
    miss = raw.get("prompt_cache_miss_tokens")
    hit_rate = (hit / prompt_tokens) if (hit is not None and prompt_tokens) else None
    return {
        "prompt_tokens": prompt_tokens,
        "cache_hit_tokens": hit,
        "cache_miss_tokens": miss,
        "hit_rate": round(hit_rate, 3) if hit_rate is not None else None,
        "completion_tokens": raw.get("completion_tokens"),
        "usage_metadata_std": std,   # LangChain 标准(看它收不收 cache_read / input_token_details)
        "raw_token_usage": raw,      # 原始(DeepSeek vendor 字段应在这)
    }


def run_blocking(llm, messages, label):
    """streaming=False: 一次阻塞调用, 只能拿总延迟(没有 TTFT)。"""
    t0 = time.perf_counter()
    resp = llm.invoke(messages)
    total = time.perf_counter() - t0
    info = extract_cache(resp)
    info.update({"label": label, "ttft_s": None, "total_s": round(total, 3)})
    return info


def run_streaming(llm, messages, label):
    """streaming=True: 手动迭代流, 计第一个 chunk 到达时间当 TTFT, 末尾聚合拿 usage。"""
    t0 = time.perf_counter()
    ttft = None
    full = None
    for chunk in llm.stream(messages):
        if ttft is None:
            ttft = time.perf_counter() - t0
        full = chunk if full is None else full + chunk
    total = time.perf_counter() - t0
    info = extract_cache(full)
    info.update({
        "label": label,
        "ttft_s": round(ttft, 3) if ttft is not None else None,
        "total_s": round(total, 3),
    })
    return info


def show(info):
    print(f"\n--- {info['label']} ---")
    print(f"  prompt_tokens     : {info['prompt_tokens']}")
    print(f"  cache_hit_tokens  : {info['cache_hit_tokens']}")
    print(f"  cache_miss_tokens : {info['cache_miss_tokens']}")
    print(f"  hit_rate          : {info['hit_rate']}")
    print(f"  completion_tokens : {info['completion_tokens']}")
    print(f"  ttft_s            : {info['ttft_s']}")
    print(f"  total_s           : {info['total_s']}")
    print(f"  [usage_metadata]  : {info['usage_metadata_std']}")
    print(f"  [raw token_usage] : {info['raw_token_usage']}")


def experiment(streaming: bool):
    mode = "streaming=True" if streaming else "streaming=False"
    print("\n" + "=" * 64)
    print(f"EXPERIMENT · {mode}")
    print("=" * 64)

    nonce = uuid.uuid4().hex[:12]
    prefix = build_long_prefix(nonce)
    messages = [
        {"role": "system", "content": prefix},
        {"role": "user", "content": "用一句话告诉我你的第(3)条准则是什么。"},
    ]

    kwargs = {"model": MODEL, "streaming": streaming}
    if streaming:
        # 不加这个, 流式聚合通常拿不到 usage。若此 kwarg 被拒, 改用:
        #   model_kwargs={"stream_options": {"include_usage": True}}
        kwargs["stream_usage"] = True
    llm = ChatDeepSeek(**kwargs)

    runner = run_streaming if streaming else run_blocking

    cold = runner(llm, messages, f"COLD ({mode})")
    show(cold)

    print(f"\n  ...等 {WARM_DELAY_S}s 让缓存落盘...")
    time.sleep(WARM_DELAY_S)

    warm = runner(llm, messages, f"WARM ({mode}, 逐字相同)")
    show(warm)

    return cold, warm


def main():
    print(f"C3-1 KV cache 探针 · model={MODEL} · 每个 streaming 模式独立 nonce, 冷→热各一次")
    experiment(streaming=False)
    experiment(streaming=True)
    print("\n" + "=" * 64)
    print("把以上全部输出贴回对话, 我用真实数字逐条验 P1-P4。")
    print("=" * 64)


if __name__ == "__main__":
    main()
