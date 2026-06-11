"""C4-2 · Skills 核心探针:渐进披露(progressive disclosure)的 token 经济学

证明 Skills 是可迁移的 context-engineering 模式,不是 Anthropic 专属特性——
在 DeepSeek 上自建一套最小渐进披露,量它对 C3"装了多少"那根轴的影响。

三个机制点 → 三组可见的数:
  机制点 1 渐进披露:  A(无 skills) / B(全 body 常驻) / C(只 description+命中 body) 的 input_tokens 对照
  机制点 2 Skills≠Tools: skill 是注入 context 的文本(下面直接拼进 system prompt),
                          不走 bind_tools、不产 tool_call —— 与 C2 的工具是两条路
  机制点 3 模型自选路由: 模型只看 description 卡片选 body,量命中率 + 误路由

C3 式曲线:把库从真 3 个 padding 到 N 个,B 随库大小线性涨(所有 body 之和),
          C 基本平(description 地板缓涨 + 永远只 1 个 body)。形状是重点,绝对值小是预判内的。

validate-first / 单一变量:
- A/B/C 只差 system prompt 一个变量;user message / model / 解码参数全锁死。
- 路由那次 LLM 调用单独计 token,不混进 A/B/C ——它是 progressive 自己的成本,诚实单列。
- 直连 model.ainvoke,不走 agent 循环(同 C3 探针隔离思路:观测机制本身就直连 model)。

跑法:  uv run python probe_skill_loading.py
"""

import asyncio
import json
import re
from pathlib import Path

from common import model  # 复用 C1/C2/C3 的同一个 deepseek-chat

SKILLS_DIR = Path("skills")
PAD_SIZES = [3, 6, 12, 24]  # 库规模档:真 3 个 + padding 到 N,画 B vs C 曲线


# ============== 1. 加载 skill 库:拆出 description 卡片 与 body ==============

def parse_skill(md_path: Path) -> dict:
    """一个 SKILL.md → {name, description, body}。
    description = frontmatter 里的路由面(模型自选只看它);body = description 之下的全文(私货)。"""
    text = md_path.read_text(encoding="utf-8")
    fm = re.search(r"^---\s*\n(.*?)\n---\s*\n(.*)$", text, re.DOTALL)
    front, body = (fm.group(1), fm.group(2)) if fm else ("", text)
    name = (re.search(r"^name:\s*(.+)$", front, re.M) or [None, md_path.parent.name])[1].strip()
    desc = (re.search(r"^description:\s*(.+)$", front, re.M) or [None, ""])[1].strip()
    return {"name": name, "description": desc, "body": body.strip()}


def load_real_skills() -> list[dict]:
    skills = [parse_skill(p) for p in sorted(SKILLS_DIR.glob("*/SKILL.md"))]
    if not skills:
        raise FileNotFoundError(f"{SKILLS_DIR}/*/SKILL.md 没找到 skill")
    return skills


def pad_to(skills: list[dict], n: int) -> list[dict]:
    """把库撑到 n 个:不足部分用合成 skill 填(描述/body 体量与真 skill 同量级),
    只为画'库越大、naive 越亏'的曲线,合成 skill 不参与路由命中统计。"""
    out = list(skills)
    i = 0
    while len(out) < n:
        i += 1
        out.append({
            "name": f"filler-skill-{i}",
            "description": f"占位技能 {i}:当用户需要处理类别 {i} 的某种特定笔记操作时使用。"
                           f"触发短语包括'操作{i}''处理类型{i}''类别{i}整理'。仅用于该类别,不与其他技能重叠。",
            "body": (f"# Filler Skill {i}\n\n这是用于撑大 skill 库规模的占位 body,"
                     f"体量与真实 skill 同量级,内含若干条款与流程步骤。\n\n"
                     "## 规则\n1. 步骤一的描述文字若干。\n2. 步骤二的描述文字若干。\n"
                     "3. 步骤三的描述文字若干。\n\n## 流程\n先做 A,再做 B,最后输出 C。") ,
        })
    return out[:n]


# ============== 2. 三种 system prompt 拼法(唯一变量) ==============

BASE_SYS = "你是知识管理助手,帮用户处理笔记。"

def sys_A() -> str:
    """A · 无 skills。"""
    return BASE_SYS

def sys_B(skills: list[dict]) -> str:
    """B · naive:所有 body 常驻 system prompt(与查询无关地全装)。"""
    blocks = "\n\n".join(f"## SKILL: {s['name']}\n{s['body']}" for s in skills)
    return BASE_SYS + "\n\n以下是你可用的全部技能手册:\n\n" + blocks

def sys_C(skills: list[dict], loaded: dict | None) -> str:
    """C · progressive:只放 description 卡片;命中的那个 skill 才把 body 注入。"""
    cards = "\n".join(f"- {s['name']}: {s['description']}" for s in skills)
    sp = BASE_SYS + "\n\n可用技能(仅简介,需要时按名加载详细手册):\n" + cards
    if loaded:
        sp += f"\n\n已加载技能手册:\n## SKILL: {loaded['name']}\n{loaded['body']}"
    return sp


# ============== 3. 机制点 3:模型自选路由(只看 description) ==============

async def route(query: str, skills: list[dict]) -> tuple[str | None, dict]:
    """给模型 description 卡片,让它选一个 skill 名(或 NONE)。返回(选中名, 路由调用的 usage)。"""
    cards = "\n".join(f"- {s['name']}: {s['description']}" for s in skills)
    msg = [
        {"role": "system", "content": "你是技能路由器。只依据下面的技能简介,判断处理用户请求最该加载哪一个技能的详细手册。"
                                       "只回技能名;若都不合适回 NONE。不要解释。"},
        {"role": "user", "content": f"技能简介:\n{cards}\n\n用户请求:{query}\n\n只输出一个技能名或 NONE:"},
    ]
    resp = await model.ainvoke(msg)
    pick = (resp.content or "").strip()
    names = {s["name"] for s in skills}
    chosen = next((n for n in names if n in pick), None)  # 容错:从回复里捞出合法 name
    return chosen, _usage(resp)


# ============== 4. 量 input_tokens 的统一入口 ==============

FIXED_QUERY_SUFFIX = "\n\n(只需确认你已读到上面的技能信息,回一句话即可。)"

def _usage(resp) -> dict:
    um = getattr(resp, "usage_metadata", None) or {}
    return {"input_tokens": um.get("input_tokens") or 0,
            "cache_read": (um.get("input_token_details") or {}).get("cache_read") or 0}

async def measure(system_prompt: str, query: str) -> dict:
    """直连 model,锁定除 system_prompt 外的一切,只取 input_tokens(不关心回答质量)。"""
    resp = await model.ainvoke([
        {"role": "system", "content": system_prompt},
        {"role": "user", "content": query + FIXED_QUERY_SUFFIX},
    ])
    return _usage(resp)


# ============== 5. 主流程 ==============

# 路由命中真值:这些 query 各自该命中哪个真 skill(合成 skill 不在内)
ROUTE_TRUTH = [
    ("给《KV cache 机制》这篇笔记一句话摘要", "note-digest"),
    ("帮我把这几篇笔记汇总成本周周回顾", "weekly-review"),
    ("《context window》这篇该链到哪些笔记?", "link-discovery"),
    ("AI Agent 设计原则这篇有多少字?", None),  # 都不该命中:这是普通工具任务,非 skill
]


async def main():
    real = load_real_skills()
    print(f"真实 skill {len(real)} 个: {[s['name'] for s in real]}\n")

    # ---- 机制点 3:路由命中率 ----
    print("=" * 60)
    print("路由命中(模型只看 description 自选)")
    print("=" * 60)
    route_tokens = []
    hit = 0
    for q, truth in ROUTE_TRUTH:
        chosen, ru = await route(q, real)
        route_tokens.append(ru["input_tokens"])
        ok = (chosen == truth)
        hit += ok
        print(f"  [{'✓' if ok else '✗'}] {q[:24]:24s} → 选 {str(chosen):14s} (真值 {truth})")
    print(f"  命中率: {hit}/{len(ROUTE_TRUTH)}   路由调用平均 input_tokens: {sum(route_tokens)//len(route_tokens)}")

    # ---- 机制点 1:A/B/C 三配置(在真 3 skill 上,固定 query) ----
    probe_q = "给《KV cache 机制》这篇笔记一句话摘要"
    loaded = next(s for s in real if s["name"] == "note-digest")  # C 命中 note-digest
    a = await measure(sys_A(), probe_q)
    b = await measure(sys_B(real), probe_q)
    c = await measure(sys_C(real, loaded), probe_q)
    print("\n" + "=" * 60)
    print(f"A/B/C input_tokens (真 {len(real)} skill, query 固定)")
    print("=" * 60)
    print(f"  A 无 skills           : {a['input_tokens']}")
    print(f"  B naive 全 body 常驻   : {b['input_tokens']}")
    print(f"  C progressive 卡片+1body: {c['input_tokens']}")
    print(f"  → B 比 A 多装: {b['input_tokens']-a['input_tokens']}   C 比 A 多装: {c['input_tokens']-a['input_tokens']}")
    print(f"  → C 相对 B 省: {b['input_tokens']-c['input_tokens']} (这就是渐进披露不装的那些 body)")

    # ---- C3 式曲线:库规模 N 增大,B 线性 vs C 平 ----
    print("\n" + "=" * 60)
    print("库规模曲线 (N 个 skill, 同一 query 命中 note-digest)")
    print("=" * 60)
    print(f"  {'N':>4} | {'B(全body)':>10} | {'C(卡片+1body)':>14} | {'B-C 省':>8}")
    curve = []
    for n in PAD_SIZES:
        lib = pad_to(real, n)
        bn = await measure(sys_B(lib), probe_q)
        cn = await measure(sys_C(lib, loaded), probe_q)
        curve.append({"N": n, "B": bn["input_tokens"], "C": cn["input_tokens"]})
        print(f"  {n:>4} | {bn['input_tokens']:>10} | {cn['input_tokens']:>14} | {bn['input_tokens']-cn['input_tokens']:>8}")

    Path("eval/results").mkdir(parents=True, exist_ok=True)
    Path("eval/results/skill_loading_probe.json").write_text(
        json.dumps({"route_hit": hit, "abc": {"A": a, "B": b, "C": c}, "curve": curve},
                   ensure_ascii=False, indent=2), encoding="utf-8")
    print("\n→ eval/results/skill_loading_probe.json")


if __name__ == "__main__":
    asyncio.run(main())
