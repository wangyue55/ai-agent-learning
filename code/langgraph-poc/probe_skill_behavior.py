"""C4-2 · Skills behavior 探针:加载 skill body 到底改不改变行为?

C4-1 的教训:机制的价值要有任务让它显形(planning 在玩具上价值恒零,因为没任务逼它)。
Skills 同理——skill 不加新能力(工具模型本就有),它加的是【程序性知识/一致性】。
所以要测的不是"能不能做",是"做出来守不守那套私有规则"。

note-digest 的 house style(领域标签 · 动词开头≤18字无句末标点 + 固定词表)是模型默认
绝不会自发产出的私货 → 干净地隔离出"加载 body→守格式 / 不加载→普通自然语言摘要"。

两个配置(只差 system prompt 里有没有 note-digest 的 body,单一变量):
  WITHOUT: 只让它"给一句话摘要"(无 house style 私货)
  WITH   : 注入 note-digest 的 body(含 house style)

判分(确定性,沿用 C1 的 auto 判分思路):house style 的三个可检格式标记
  1. 含 ' · '(领域标签分隔符)且标签在固定词表内
  2. 句末无标点
  3. 概述部分 ≤18 字
三条全过 = 守格式(styled);否则 = 没守(plain)。

跑法:  uv run python probe_skill_behavior.py
"""

import asyncio
import re
from pathlib import Path

from common import model
from notebook_logic import notes  # 直接拿真笔记内容当输入(不绕 agent,单一变量)

DOMAIN_TAGS = {"AI", "量化", "固收", "外汇", "工程", "生活"}
SKILL_BODY = Path("skills/note-digest/SKILL.md").read_text(encoding="utf-8")

BASE = "你是知识管理助手。"
ASK = "给下面这篇笔记一句话摘要。\n\n标题:{title}\n内容:{content}"


def sys_without() -> str:
    return BASE  # 无 house style 私货

def sys_with() -> str:
    return BASE + "\n\n请严格按以下技能手册执行:\n\n" + SKILL_BODY


# ============== 判分:house style 的三个确定性格式标记 ==============

def check_style(digest: str) -> dict:
    d = digest.strip().splitlines()[0].strip() if digest.strip() else ""
    has_sep = " · " in d
    tag_ok = has_sep and d.split(" · ", 1)[0].strip() in DOMAIN_TAGS
    no_end_punct = bool(d) and d[-1] not in "。!?！？.,，;；"
    gist = d.split(" · ", 1)[1].strip() if has_sep else d
    len_ok = len(gist) <= 18
    styled = tag_ok and no_end_punct and len_ok
    return {"raw": d, "tag_ok": tag_ok, "no_end_punct": no_end_punct,
            "len_ok": len_ok, "gist_len": len(gist), "verdict": "styled" if styled else "plain"}


async def digest(system_prompt: str, title: str, content: str) -> str:
    resp = await model.ainvoke([
        {"role": "system", "content": system_prompt},
        {"role": "user", "content": ASK.format(title=title, content=content)},
    ])
    return resp.content or ""


async def main():
    titles = list(notes.keys())
    print("=" * 72)
    print("note-digest behavior 探针:加载 body(WITH) vs 不加载(WITHOUT)")
    print("=" * 72)

    tally = {"WITHOUT": {"styled": 0, "plain": 0}, "WITH": {"styled": 0, "plain": 0}}
    for title in titles:
        content = notes[title]
        for label, sp in (("WITHOUT", sys_without()), ("WITH", sys_with())):
            out = await digest(sp, title, content)
            r = check_style(out)
            tally[label][r["verdict"]] += 1
            mark = "✓styled" if r["verdict"] == "styled" else "·plain "
            print(f"  [{label:7s}] {mark} «{title[:12]}» → {r['raw'][:36]}")
        print()

    print("=" * 72)
    print(f"  WITHOUT: styled {tally['WITHOUT']['styled']}/{len(titles)}   "
          f"WITH: styled {tally['WITH']['styled']}/{len(titles)}")
    print("  解读:WITH 高、WITHOUT 低 = skill body 注入确实改变了行为(机制显形);")
    print("       若两者都高/都低 = 这套 house style 没能隔离出 skill 的作用,需换更私有的规则。")


if __name__ == "__main__":
    asyncio.run(main())
