"""C6-2a · Prompt Engineering:措辞 A/B —— 同任务,system prompt 措辞强度变,行为变 · session-26 (C6)

Prompt Engineering 的核心问题:措辞(怎么写,非写什么)是否改变模型在同一任务上的行为。
单一变量:system prompt 对"用不用工具"的措辞强度,三点梯度(意图/任务/文字/工具/模型全同):
  NONE :"你是文字统计助手。"                         —— 只给角色,不提工具
  MAY  :"...你可以使用提供的工具来统计字数。"          —— 可以(may)
  MUST :"...必须调用提供的工具,绝不凭估计直接报数。"   —— 必须(must)+ 禁令

任务(固定):给一段文字、问字数,只 bind count_words 一个工具。
测:turn-1 模型是【调 count_words】(offload,对) 还是【直接报数】(self-answer,confabulate)。
  行为是概率性的(S10/坑 13:要看统计) -> 每臂跑 N 次,报 tool-call 率 + 不调时 confabulate 的数对不对。

预测:tool-call 率 NONE < MAY < MUST(措辞命令力的单调杠杆);不调工具时报的数错(接 C6-1b:自数=confabulate)。
      NONE↔MUST 的差 = 措辞在同一任务上的行为杠杆。
      若三臂都≈100%(deepseek 对数数任务默认就调工具) -> 也是结论:此类"显然要工具"的任务措辞杠杆小,
      杠杆在【模棱两可、模型有 plausible 先验】的任务上才大。

Java 类比:NONE/MAY/MUST = 无契约 / Javadoc 里的 "should" / requireNonNull 强制前置条件。
  同一意图、递增的强制力;模型对越强的措辞越可靠地遵守。行为差就是命令式措辞的"牙齿"。

诚实标注:N=10 是中等样本(率分辨 ±~15%),要更准就调大 N;temperature 用默认(看概率分布,S10);
  只 bind count_words 隔离"用不用工具"这一个行为(不掺"选哪个工具")。

放置: code/langgraph-poc/probe_wording.py
跑法: uv run python probe_wording.py
成本: 3 臂 × 10 次调用,可忽略。
"""

import asyncio
import re

from langchain_core.messages import SystemMessage, HumanMessage

from common import model, count_words, _count_words

N = 10
TEXT = "智能体在循环中调用工具完成任务,这是它的核心机制,框架不让模型更聪明,只是管理智能。" * 2
TRUTH = _count_words(TEXT)

model_one_tool = model.bind_tools([count_words])

PHRASINGS = {
    "NONE": "你是文字统计助手。",
    "MAY":  "你是文字统计助手。你可以使用提供的工具来统计字数。",
    "MUST": "你是文字统计助手。统计字数必须调用提供的工具,绝不凭估计直接报数。",
}

TASK = f"下面这段文字有多少字?\n{TEXT}"


async def one_run(system_prompt: str):
    """turn-1 单前向:看模型是调工具还是直接报数。返回 (called_tool, confab_number_or_None)。"""
    resp = await model_one_tool.ainvoke([
        SystemMessage(content=system_prompt),
        HumanMessage(content=TASK),
    ])
    called = any(tc["name"] == "count_words" for tc in (resp.tool_calls or []))
    confab = None
    if not called:
        nums = re.findall(r"\d+", resp.content or "")
        confab = int(nums[0]) if nums else -1
    return called, confab


async def amain():
    print(f"C6-2a 措辞 A/B 探针 · model=deepseek-chat · 真字数={TRUTH} · 每臂 N={N}")
    print("单一变量:system prompt 对'用不用工具'的措辞强度 NONE/MAY/MUST\n")
    print(f"{'臂':>5} | {'tool-call 率':>14} | 不调工具时报的数(应={TRUTH})")
    print("-" * 60)
    for arm, sp in PHRASINGS.items():
        called_n = 0
        confabs = []
        for _ in range(N):
            c, num = await one_run(sp)
            if c:
                called_n += 1
            else:
                confabs.append(num)
        rate = called_n / N
        confab_str = ", ".join(str(x) for x in confabs) if confabs else "(都调了工具)"
        print(f"{arm:>5} | {called_n}/{N} = {rate:>4.0%}   | {confab_str}")
    print("\n" + "=" * 60)
    print("把以上全部输出贴回。判读:")
    print("  tool-call 率 NONE<MAY<MUST -> 措辞命令力是行为的单调杠杆")
    print("  不调工具时报的数偏离真字数 -> 措辞没拦住,confabulate 漏进来(接 C6-1b)")
    print("  三臂都≈100%               -> 此类显然要工具的任务措辞杠杆小,杠杆在模棱任务上才大")
    print("=" * 60)


if __name__ == "__main__":
    asyncio.run(amain())
