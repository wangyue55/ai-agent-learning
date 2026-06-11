"""C6-1b · Context 编排:第三层脚本「执行不进 context」探针 · session-26 (C6)

兑现 C4-2 留的接口 2:渐进披露第三层 = skill body 引用捆绑脚本,模型决定执行时
脚本在外面跑、代码与中间数据【不进 context window】,只把结果回灌 ——
这正是"单 skill 携带的 context 实际无界"那句话的机制。第三层在机制上 = skill 把
重活委派给 out-of-context 的可执行体(= C2 tool 的执行模型:执行在别处、只回产物)。

单一变量(接 C3/C5-2 "直连 model 不走 graph"):同一个数字数任务,唯一变量 =
【字数这步在哪算】:
  IN-CONTEXT (model 自己做):笔记正文读进 context,模型在自己推理里逐字数。
                            footprint 随正文长度 L 线性涨;算得准不准看模型能力(概率性)。
  OUT-OF-CONTEXT(脚本执行) :body 只让模型调脚本 count_note_words(title),脚本读盘内部数、
                            只回整数;正文【从不进 context】。footprint 对 L 平(O(1));结果脚本确定精确。

量两件事:
  (1) footprint 形状:input_tokens vs 正文长度 L,IN(升线 O(L)) vs OUT(平 O(1))。
  (2) 正确性     :模型 in-context 数 vs 脚本数,对 ground truth(_count_words)。
                  接 C4-2 Finding 6 —— 模型精确计数是能力上限,长文必偏;脚本确定精确。

预测:第三层脚本在 footprint(O(1) vs O(L))【和】正确性(精确 vs 概率性偏)两条上同时赢,
      两个赢叠加 —— 正是真实 skill 把重活塞进捆绑脚本的原因。

诚实标注(贯穿 C4-1/C4-2/C5-2 的任务套缺陷):知识库正文短,L 用合成文本 pad 出来画曲线
      (同 C4-2 probe_skill_loading 的 pad_to);footprint 是 cost 信号、任何尺度确定可见(C3)。
      探针 bypass agent loop、只量"模型会看到的 prompt",隔离 footprint 这一个变量(同 C3/C5-2)。
      OUT 在真实 loop 里多一个 O(1) 回灌轮(脚本结果那个整数),仍平。正确性单次采样,关键档可 repeat=3。

放置: code/langgraph-poc/probe_third_layer.py  (与 common.py / notebook_logic.py 同目录)
跑法: uv run python probe_third_layer.py
成本: footprint = 6 次 max_tokens=1 调用;正确性 = 3 次。可忽略。
"""

import asyncio
import re

from langchain_core.messages import SystemMessage, HumanMessage
from langchain_deepseek import ChatDeepSeek

from common import model, _count_words   # 复用单一来源(坑 10);_count_words = 脚本的 ground-truth 计数核

# footprint 专用 model:只量 input_tokens,max_tokens 压到 1 不掺 decode(同 probe_cache_latency 法)
fp_model = ChatDeepSeek(model="deepseek-chat", streaming=True, max_tokens=1)

# 合成不同长度的"笔记正文"(pad 出曲线,同 C4-2 pad_to)
BASE = "智能体在循环中调用工具完成任务,这是它的核心机制。"
LENGTHS = [3, 15, 60]   # BASE 重复次数 -> 短/中/长三档正文


def make_note(repeat: int) -> str:
    return BASE * repeat


# 两版 skill body —— 唯一变量是"字数这步在哪算";措辞长度刻意拉平,基线偏移恒定,看的是斜率
BODY_IN = (
    "你是字数统计助手。规则:笔记正文已读入下面,你必须【自己逐字数】这段正文的字数,"
    "不准调用任何工具或脚本,在你自己的推理里数完。最后只回一个整数,不要别的话。"
)
BODY_OUT = (
    "你是字数统计助手。规则:不要把正文读进来自己数,数字数时调用脚本 count_note_words(title),"
    "脚本会读盘、内部数好、只回整数给你,你只需把脚本结果转述。最后只回一个整数,不要别的话。"
)


async def measure_footprint(messages) -> int:
    """直连 model,只取 input_tokens(= 模型会看到的 prompt 规模 = footprint)。"""
    resp = await fp_model.ainvoke(messages)
    um = getattr(resp, "usage_metadata", None) or {}
    return um.get("input_tokens")


async def count_in_context(note_text: str) -> int:
    """IN-CONTEXT:正文进 context,让模型自己数,捞它回的整数(概率性,单次采样)。"""
    resp = await model.ainvoke([
        SystemMessage(content=BODY_IN),
        HumanMessage(content=f"笔记正文:\n{note_text}\n\n这段正文多少字?只回一个整数。"),
    ])
    nums = re.findall(r"\d+", resp.content or "")
    return int(nums[0]) if nums else -1


def script_count(note_text: str) -> int:
    """OUT-OF-CONTEXT 的"脚本":直接 _count_words,正文从不进 model context,结果确定精确。"""
    return _count_words(note_text)


async def amain():
    print("C6-1b 第三层脚本「执行不进 context」探针 · model=deepseek-chat")
    print("唯一变量:字数这步在 context 内算(IN) 还是脚本外算(OUT)\n")
    print(f"{'L(repeat)':>9} | {'真字数':>6} | {'IN footprint':>12} | {'OUT footprint':>13} | {'IN 数得对?':>12}")
    print("-" * 74)

    in_fp, out_fp = [], []
    for r in LENGTHS:
        note = make_note(r)
        truth = script_count(note)

        msgs_in = [SystemMessage(content=BODY_IN),
                   HumanMessage(content=f"笔记正文:\n{note}\n\n这段正文多少字?只回一个整数。")]
        msgs_out = [SystemMessage(content=BODY_OUT),
                    HumanMessage(content=f"笔记「note-{r}」多少字?")]

        fp_in = await measure_footprint(msgs_in)
        fp_out = await measure_footprint(msgs_out)
        model_count = await count_in_context(note)

        in_fp.append(fp_in)
        out_fp.append(fp_out)
        ok = "✓" if model_count == truth else f"✗(数成{model_count})"
        print(f"{r:>9} | {truth:>6} | {fp_in:>12} | {fp_out:>13} | {ok:>12}")

    def slope(xs):
        return round((xs[-1] - xs[0]) / (LENGTHS[-1] - LENGTHS[0]), 2)

    print("\n" + "=" * 74)
    print(f"IN  footprint 斜率 ≈ {slope(in_fp)} tok / repeat   -> 随正文 O(L) 升")
    print(f"OUT footprint 斜率 ≈ {slope(out_fp)} tok / repeat   -> 对正文 ~平(O(1))")
    print("把以上全部输出贴回。判读:")
    print("  OUT 平 + IN 升        -> 第三层脚本把 footprint O(L)->O(1)(执行不进 context)")
    print("  IN 长档数得越来越离谱 -> 接 C4-2 F6:模型精确计数是能力限,脚本确定精确")
    print("  两个赢叠加            = 真实 skill 把重活塞进捆绑脚本的根因")
    print("=" * 74)


if __name__ == "__main__":
    asyncio.run(amain())
