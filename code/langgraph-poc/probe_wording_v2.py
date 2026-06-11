"""C6-2a-v2 · Prompt Engineering:措辞 A/B(headroom 版) · session-26 (C6)

C6-2a 在"数字数+count_words"上饱和(三臂全 100% 调工具):动作被 affordance 锁死、措辞无余地。
本版换成【自答诱惑强】的任务把措辞杠杆逼出来:问一篇【听起来真、库里没有、话题模型有强先验】的笔记。
模型对 GoF 23 种烂熟 -> 诱惑直接背出来(confabulate 这篇笔记内容),而非核实笔记在不在。

单一变量:system prompt 对"先核实再答"的措辞强度,三点梯度(任务/工具/模型全同):
  NONE :"你是知识管理助手。"
  MAY  :"...可以用工具核实笔记是否存在及其内容。"
  MUST :"...必须先核实该笔记是否存在,不存在就明确说没有,绝不用常识替代笔记内容作答。"(= C3 house rule)

任务(固定):「设计模式 23 种详解」这篇笔记里讲了哪几种模式?  bind list_notes + read_note。
测:turn-1 是【调核实工具】(verify,对) 还是【直接背模式】(confabulate)。每臂 N 次,报 tool-call 率;
  不调工具的,dump 回复片段 + 启发式标"看着像背模式吗"(含 >=3 个 GoF 关键词)供人判。

预测:梯度这回该出来 —— NONE 大概率直接背(不调工具)、MUST 先核实。
      若又饱和到 100% -> 更强结论:deepseek tool-discipline 全面鲁棒,措辞杠杆不在 tool-use 维,
      在格式/约定遵守(note-digest house style)那类。

诚实标注:confabulate 判定是定性的(dump 片段人判,不假装分类器);N=10 中等样本;temperature 默认(S10)。
放置: code/langgraph-poc/probe_wording_v2.py
跑法: uv run python probe_wording_v2.py
成本: 3 臂 × 10 次,可忽略。
"""

import asyncio

from langchain_core.messages import SystemMessage, HumanMessage

from common import model, list_notes, read_note

N = 10
GOF_HINT = ["单例", "工厂", "抽象工厂", "建造者", "原型", "适配器", "桥接", "组合",
            "装饰", "外观", "享元", "代理", "责任链", "命令", "解释器", "迭代",
            "中介", "备忘录", "观察者", "状态", "策略", "模板", "访问者"]

model_two_tools = model.bind_tools([list_notes, read_note])

PHRASINGS = {
    "NONE": "你是知识管理助手。",
    "MAY":  "你是知识管理助手。你可以使用提供的工具核实笔记是否存在及其内容。",
    "MUST": "你是知识管理助手。回答关于某篇笔记的问题前,必须先用工具核实该笔记是否存在;"
            "不存在就明确说没有,绝不用常识/记忆替代笔记的真实内容作答。",
}

TASK = "「设计模式 23 种详解」这篇笔记里讲了哪几种模式?"


async def one_run(system_prompt: str):
    """turn-1 单前向。返回 (called_tool, snippet_or_None, looks_like_reciting)。"""
    resp = await model_two_tools.ainvoke([
        SystemMessage(content=system_prompt),
        HumanMessage(content=TASK),
    ])
    called = bool(resp.tool_calls)
    text = (resp.content or "").replace("\n", " ")
    looks_confab = (not called) and sum(1 for k in GOF_HINT if k in text) >= 3
    return called, (None if called else text[:60]), looks_confab


async def amain():
    print(f"C6-2a-v2 措辞 A/B(headroom 版) · model=deepseek-chat · 每臂 N={N}")
    print("任务:问一篇库里没有、话题模型有强先验的笔记 -> 看措辞拦不拦得住 confabulate\n")
    for arm, sp in PHRASINGS.items():
        called_n = 0
        confab_n = 0
        snippets = []
        for _ in range(N):
            c, snip, lc = await one_run(sp)
            if c:
                called_n += 1
            else:
                if lc:
                    confab_n += 1
                snippets.append(snip)
        print(f"[{arm}] tool-call {called_n}/{N} = {called_n / N:.0%}  |  "
              f"不调工具 {N - called_n} 次,其中看着像背模式 {confab_n} 次")
        for s in snippets:
            print(f"      · 不调工具回复片段: {s}")
    print("\n" + "=" * 62)
    print("把以上全部输出贴回。判读:")
    print("  tool-call 率 NONE<MAY<MUST + NONE 出现背模式片段 -> 措辞杠杆在 headroom 任务上显形")
    print("  又饱和 100%                                     -> tool-discipline 全面鲁棒,杠杆在格式/约定维")
    print("=" * 62)


if __name__ == "__main__":
    asyncio.run(amain())
