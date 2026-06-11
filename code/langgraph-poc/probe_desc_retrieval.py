"""C6-1c · Context 编排:描述层检索「第二层渐进披露」探针 · session-26 (C6)

兑现 C4-2 Finding 3 / 接口 3,补框架轴 2(何时进/装哪些)。
C4-2 发现:渐进披露收敛了 body 层(只装命中的 1 个),但【描述层仍是 O(N)】(全部卡片常驻)。
库上千时连全描述都扛不住 -> 第二层渐进披露:对描述做检索,只把 top-k 相关描述喂模型,不全装。
真实产品答案(C4-2 对照):Anthropic 按需安装/策划活跃集;Hermes 紧凑索引+分类。

单一变量(同 C6-1b 结构,搬到描述层):query + ground-truth 固定,只变 N(库规模)。
两臂:
  ALL      (C4-2 的 C,O(N)):全部 N 张描述卡进 prompt。footprint 随 N 升;召回完美(对的卡一直在)。
  RETRIEVE (top-k,O(k)~平) :检索器对 N 张描述打分、取 top-k,只这 k 张进 prompt。footprint 平。

量两件事:
  (1) footprint 形状:描述层 input_tokens vs N,ALL(升线 O(N)) vs RETRIEVE(平 O(k))。
  (2) 召回率(新维度):ground-truth skill 还在不在 top-k。—— 这是 C6-1a/b 没有的【有损】维度:
      C6-1b 脚本无损(精确计数),检索可能漏掉真正该用的 skill。recall 失则下游路由【无法挽回】
      (卡都没进来),所以 recall 是端到端路由命中的天花板。正是上一段讨论"投影有损"在描述层的化身。

预测:RETRIEVE footprint 对 N 平、ALL 随 N 升(O(N)->O(k));但库里一旦有近重复描述,召回会失 ——
      keyword 检索按表面词排序,被 echo 了 query 措辞的近义副本挤掉规范 skill。
      故意放 3 个近义副本(表面词命中比规范 note-digest 还高)让失败确定发生:真实大库里
      多作者各写一版"摘要"skill 是常态,正是 keyword 检索栽跟头、embedding/策划才救得了的地方。

诚实标注:recall 绝对值随检索器质量变(embedding 更好,留可选加深);库用 3 真 + 3 近义副本 + far
      filler pad 出 N(同 C4-2 pad_to);footprint 是 cost 信号任何尺度确定可见(C3);
      探针 bypass loop,footprint 用真 input_tokens、召回本地算,隔离单变量(同 C3/C5-2/C6-1b)。

放置: code/langgraph-poc/probe_desc_retrieval.py
跑法: uv run python probe_desc_retrieval.py
成本: footprint = 2 臂 × 5 档 N 的 max_tokens=1 调用;召回本地算不花钱。可忽略。
"""

import asyncio
import math
from collections import Counter

from langchain_core.messages import SystemMessage, HumanMessage
from langchain_deepseek import ChatDeepSeek

from common import model  # 触发 load_dotenv;footprint 用独立小 model

fp_model = ChatDeepSeek(model="deepseek-chat", streaming=True, max_tokens=1)

QUERY = "帮我把这篇笔记整理成数字化摘要"
GROUND_TRUTH = "note-digest"
TOP_K = 3
N_GRID = [3, 6, 10, 30, 100]

# 3 个真 skill(描述按 C4-2 "何时用+触发+互斥划界" 风格;note-digest 措辞规范、不 echo query 原句)
REAL_SKILLS = [
    ("note-digest",
     "为单篇笔记生成结构化的数字提要。何时用:需要某篇笔记的提要时。触发:提炼这篇、做提要、数字化整理。不用于多篇汇总,那是 weekly-review。"),
    ("link-discovery",
     "发现笔记之间的潜在链接。何时用:想知道某篇笔记与库里其他笔记的关联时。触发:找关联、相关笔记、链接发现。不用于摘要,那是 note-digest。"),
    ("weekly-review",
     "把一周多篇笔记汇总成周回顾。何时用:要跨多篇的周期性回顾时。触发:周回顾、本周总结。不用于单篇,那是 note-digest。"),
]
# 近义副本:措辞 echo 了 query「这篇笔记整理成数字化摘要」,表面词命中比规范的 note-digest 还高。
# 真实大库里近重复描述很常见(多作者各写一版"摘要"skill);keyword 检索分不清哪个是规范的那个。
NEAR_DUP = [
    ("digest-classic", "把这篇笔记整理成数字化摘要。何时用:要数字化摘要时。触发:整理摘要、数字化摘要。"),
    ("digest-quick",   "快速把这篇笔记整理成数字化摘要清单。何时用:要快速摘要时。触发:快速摘要、数字化摘要。"),
    ("digest-auto",    "自动把这篇笔记整理成数字化摘要并归档。何时用:要自动摘要时。触发:自动摘要、数字化摘要。"),
]
# 远距 filler:只共享"笔记"等常见词,不该进 top-k
FAR_POOL = [
    ("tag-cleaner", "清理笔记里冗余标签。触发:清理标签。"),
    ("calendar-sync", "同步笔记日程到日历。触发:同步日历。"),
    ("citation-format", "整理引用为规范格式。触发:参考文献。"),
    ("image-caption", "给笔记图片生成说明。触发:配图说明。"),
    ("backlink-graph", "画笔记反链关系图。触发:关系图。"),
    ("note-export", "导出笔记为 PDF。触发:导出PDF。"),
    ("draft-merge", "合并多份草稿。触发:合并草稿。"),
    ("footnote-fix", "修正脚注编号。触发:脚注。"),
]


def make_library(n: int):
    """3 真 + 3 近义副本(n>3 才加) + far filler pad 到 n。循环改名保唯一。"""
    lib = list(REAL_SKILLS)
    if n > 3:
        lib += NEAR_DUP
    i = 0
    while len(lib) < n:
        name, desc = FAR_POOL[i % len(FAR_POOL)]
        suf = i // len(FAR_POOL)
        lib.append((name if suf == 0 else f"{name}-{suf}", desc))
        i += 1
    return lib[:n]


def bigrams(text: str):
    t = "".join(text.split())
    return [t[i:i + 2] for i in range(len(t) - 1)] if len(t) >= 2 else [t]


def rank_all(query: str, lib):
    """BM25-lite:query 的字 bigram,命中描述则加该 bigram 的 IDF(库内罕见词权重高)。
    返回按相关度降序的 name 列表;同分按 name 升序(稳定可复现)。"""
    docs = [(name, set(bigrams(desc))) for name, desc in lib]
    N = len(docs)
    df = Counter()
    for _, bg in docs:
        for g in bg:
            df[g] += 1
    q = set(bigrams(query))
    scored = [(sum(math.log((N + 1) / (df[g] + 0.5)) for g in q if g in bg), name)
              for name, bg in docs]
    scored.sort(key=lambda x: (-x[0], x[1]))
    return [name for _, name in scored]


BASE_SYS = "你是知识管理助手。可用技能(仅简介,需要时按名加载详细手册):\n"


def cards_text(lib):
    return "\n".join(f"- {name}: {desc}" for name, desc in lib)


async def measure_footprint(lib):
    resp = await fp_model.ainvoke([
        SystemMessage(content=BASE_SYS + cards_text(lib)),
        HumanMessage(content=QUERY),
    ])
    um = getattr(resp, "usage_metadata", None) or {}
    return um.get("input_tokens")


async def amain():
    print("C6-1c 描述层检索「第二层渐进披露」探针 · model=deepseek-chat")
    print(f"query 固定 -> ground-truth={GROUND_TRUTH};top_k={TOP_K};只变 N\n")
    print(f"{'N':>4} | {'ALL fp':>7} | {'RETRIEVE fp':>11} | {'GT 排名':>7} | {'top-3 召回?':>11}")
    print("-" * 58)

    all_fp, ret_fp = [], []
    for n in N_GRID:
        lib = make_library(n)
        ranked = rank_all(QUERY, lib)
        topk = ranked[:TOP_K]
        ret_lib = [(name, dict(lib)[name]) for name in topk]

        fp_all = await measure_footprint(lib)
        fp_ret = await measure_footprint(ret_lib)
        all_fp.append(fp_all)
        ret_fp.append(fp_ret)

        gt_rank = ranked.index(GROUND_TRUTH) + 1 if GROUND_TRUTH in ranked else -1
        recall = "✓" if GROUND_TRUTH in topk else "✗漏"
        print(f"{n:>4} | {fp_all:>7} | {fp_ret:>11} | {gt_rank:>7} | {recall:>11}")

    # recall vs k 旋钮(固定 N=最大):同一个库,放宽 k 召回如何回来
    ranked = rank_all(QUERY, make_library(N_GRID[-1]))
    r = ranked.index(GROUND_TRUTH) + 1
    knob = "  ".join(f"@{k}:{'✓' if r <= k else '✗'}" for k in (1, 3, 5, 10))
    print(f"\nN={N_GRID[-1]} 下 GT(note-digest)排第 {r} 位 -> recall@k 旋钮: {knob}")

    def slope(xs):
        return round((xs[-1] - xs[0]) / (N_GRID[-1] - N_GRID[0]), 2)

    print("=" * 58)
    print(f"ALL      footprint 斜率 ≈ {slope(all_fp)} tok/skill -> 描述层 O(N) 升")
    print(f"RETRIEVE footprint 斜率 ≈ {slope(ret_fp)} tok/skill -> 对 N ~平(O(k))")
    print("把以上全部输出贴回。判读:")
    print("  RETRIEVE 平 + ALL 升  -> 第二层渐进披露把描述层 O(N)->O(k)(只装 top-k)")
    print("  N≥6 出现 ✗漏          -> 检索有损:规范 skill 被近义副本挤出 top-k,下游路由无法挽回")
    print("  recall@k 旋钮         -> k 是 footprint<->召回 的旋钮;keyword 分不清近重复,embedding/策划才救")
    print("=" * 58)


if __name__ == "__main__":
    asyncio.run(amain())
