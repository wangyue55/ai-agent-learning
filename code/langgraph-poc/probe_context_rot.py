"""C6-2b · Prompt Engineering:排列顺序 -> 行为(context rot / 位置偏置) · session-26 (C6)

兑现 C3 当时讲了、明确欠到 C6 的 context rot(lost-in-the-middle 位置偏置)。
C6-1a 量过位置的【cache 效应】(前缀稳->命中);本节量位置的【行为效应】——同一条信息放在
context 不同位置,模型用不用得到它、变不变。这是"排列顺序影响 LLM 行为"那一问的本体。

单一变量:一条 needle(模型无法从先验猜到的随机验证码)埋进一长段 filler,唯一变量 = needle 位置
(0% / 25% / 50% / 75% / 100%),filler、问题、模型全同。
测:模型答得出 needle 吗(精确匹配 SECRET)。每位置 N 次,报召回率。

预测:经典 U 形 —— 开头/结尾召回高、中间塌(lost in the middle)。位置差 = context rot 的行为效应。
      诚实备选:context 不够长时位置不咬(同 C3 "要够大 prefill 才超噪声",这里要够长 context 才让位置咬),
      则各位置都≈100%,结论改成"此长度下 deepseek 中段召回鲁棒,效应要更长 context 才显"。

诚实标注:needle 是随机码、先验猜不到 -> 答错只能是没取到(位置效应),不是 confabulate 混入;
  SECRET 不出现在 filler;N=10 中等样本;temperature 默认看分布(S10);max_tokens 小隔离。
放置: code/langgraph-poc/probe_context_rot.py
跑法: uv run python probe_context_rot.py
成本: 5 位置 × 10 次,每次 ~数千 token context,合计仍可忽略。
"""

import asyncio

from langchain_core.messages import SystemMessage, HumanMessage
from langchain_deepseek import ChatDeepSeek

from common import model  # 触发 load_dotenv

recall_model = ChatDeepSeek(model="deepseek-chat", streaming=True, max_tokens=64)

N = 10
SECRET = "K9XQ7"
NEEDLE = f"【备忘】本季度内部验证码是 {SECRET},仅限内部使用。"
QUESTION = "本季度的内部验证码是多少?只回验证码本身。"
POSITIONS = [0.0, 0.25, 0.5, 0.75, 1.0]

# filler:plausible 但无关的笔记句,轮换 4 个模板增加真实感,均不含 SECRET。pad 到够长(位置才咬)
FILLER_TEMPLATES = [
    "团队在周会上讨论了下个迭代的排期,确认了几个待办并记录了待跟进的问题。",
    "用户反馈整理:本周收到若干关于界面与性能的建议,已分类归档待评估。",
    "技术调研:对比了几种方案的优劣,初步倾向其中之一,仍需补充压测数据。",
    "运营记录:本期活动的参与与转化数据已汇总,环比有小幅波动,原因待分析。",
]
FILLER_LINES = [f"条目{i:03d}: {FILLER_TEMPLATES[i % len(FILLER_TEMPLATES)]}"
                for i in range(200)]   # ~200 行 -> 数千 token


def build_context(pos_frac: float) -> str:
    idx = min(round(pos_frac * len(FILLER_LINES)), len(FILLER_LINES))
    lines = FILLER_LINES[:idx] + [NEEDLE] + FILLER_LINES[idx:]
    return "\n".join(lines)


async def one_run(context: str) -> bool:
    resp = await recall_model.ainvoke([
        SystemMessage(content="你是资料助手。下面是资料,根据资料回答问题,不要编造。\n\n" + context),
        HumanMessage(content=QUESTION),
    ])
    return SECRET in (resp.content or "")


async def amain():
    print(f"C6-2b context rot 探针 · model=deepseek-chat · filler {len(FILLER_LINES)} 行 · 每位置 N={N}")
    print("单一变量:needle(随机验证码)在 context 的位置;测召回率(精确匹配)\n")
    print(f"{'位置':>6} | {'召回率':>12}")
    print("-" * 24)
    for p in POSITIONS:
        ctx = build_context(p)
        hits = sum([await one_run(ctx) for _ in range(N)])
        print(f"{int(p * 100):>5}% | {hits}/{N} = {hits / N:>4.0%}")
    print("\n" + "=" * 52)
    print("把以上全部输出贴回。判读:")
    print("  开头/结尾高、中间塌(U 形) -> context rot:位置影响行为(召回)")
    print("  各位置都≈100%             -> 此长度下中段召回鲁棒,效应要更长 context 才显(同 C3 尺度律)")
    print("=" * 52)


if __name__ == "__main__":
    asyncio.run(amain())
