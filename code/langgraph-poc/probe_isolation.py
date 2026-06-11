"""C5-2 · 隔离探针:量"隔离的收益侧"——supervisor context 经济学。

C5-1 量了隔离的【代价】(cache 命中掉到 0.74,Finding 4)。
本探针量【收益】:supervisor 这个 LLM,喂它【压缩报告】(ISOLATED,真隔离现行)
vs 喂它【完整 worker 轨迹】(LEAKY,反事实/不隔离),context input_tokens 差多少,
以及随 worker 累积数 k 怎么涨。接 C3"装了多少"轴。

单一变量(仿 C4-2 probe_skill_loading):唯一变量是"supervisor 看到的 worker 信息粒度",
其余(system prompt / 用户请求 / 累积到第几个 worker)两版完全一致。

预测(先摆出来好被驳):大概率和 C4-2 同形——隔离【不】把 supervisor context 变 O(1),
而是"更缓的线性":两版都随 k 线性涨,但斜率不同,省幅 = report:trajectory 体量比,
正如 C4-2 省幅 = description:body 比值。若如此,C5"收益与代价同源"被钉成两个数。

跑法(harvest 之后):
    uv run python harvest_isolation.py        # Step 0:落盘真实 worker 数据
    uv run python probe_isolation.py          # 本探针
"""

import json
from pathlib import Path

from common import model

HARVEST = Path("eval/results/harvest-isolation.json")


def build_supervisor_context(user_req: str, workers: list, k: int, mode: str) -> str:
    """构造【累积到第 k 个 worker】时 supervisor 真正会读到的 context。
    两版唯一差别在 worker 信息粒度:
      isolated → 每 worker 一行压缩报告(worker_reports 管道)
      leaky    → 每 worker 完整轨迹(含工具入参 + read_note 整篇正文)
    其余(SUPERVISOR_SYS / 用户请求 / 累积条数 k)严格一致 = 单一变量。"""
    from agent_multi import SUPERVISOR_SYS
    chunks = []
    for w in workers[:k]:
        if mode == "isolated":
            chunks.append(f"- {w['name']} 执行「{w['task']}」→ {w['report']}")
        else:  # leaky
            chunks.append(f"- {w['name']} 执行「{w['task']}」,完整过程:\n{w['trajectory_text']}")
    body = "\n".join(chunks) or "(还没有任何专员报告)"
    return (f"{SUPERVISOR_SYS}\n\n"
            f"用户原始请求:{user_req}\n\n已有专员信息:\n{body}\n\n请决定下一步。")


def measure_input_tokens(context: str) -> int:
    """直连 model 量 input_tokens(同 C4-2 measure):发一条极短上限的调用,只取 usage 的 input。
    这是 vendor 真实计的 prompt token,不是本地估算。"""
    resp = model.invoke(
        [{"role": "user", "content": context}],
        max_tokens=1,
    )
    um = getattr(resp, "usage_metadata", None) or {}
    return um.get("input_tokens") or 0


def main():
    if not HARVEST.exists():
        raise SystemExit(f"先跑 harvest_isolation.py 生成 {HARVEST}")
    data = json.loads(HARVEST.read_text(encoding="utf-8"))
    user_req, workers = data["task"], data["workers"]
    n = len(workers)

    print(f"任务: {user_req}")
    print(f"harvest 到 {n} 个 worker\n")
    print(f"{'k':>2} | {'ISOLATED':>9} | {'LEAKY':>9} | {'ratio':>6} | {'Δ(leaky-iso)':>12}")
    print("-" * 52)

    rows = []
    for k in range(1, n + 1):
        iso = measure_input_tokens(build_supervisor_context(user_req, workers, k, "isolated"))
        leak = measure_input_tokens(build_supervisor_context(user_req, workers, k, "leaky"))
        ratio = leak / iso if iso else 0
        rows.append((k, iso, leak, ratio, leak - iso))
        print(f"{k:>2} | {iso:>9} | {leak:>9} | {ratio:>5.2f}x | {leak-iso:>+12}")

    # 线性斜率(每多 1 个 worker,两版各多吃多少 token)= 体量比的直接读数
    if n >= 2:
        iso_slope = (rows[-1][1] - rows[0][1]) / (n - 1)
        leak_slope = (rows[-1][2] - rows[0][2]) / (n - 1)
        print("\n== 斜率(每 +1 worker 的 token 增量)==")
        print(f"  ISOLATED ≈ {iso_slope:+.1f} tok/worker")
        print(f"  LEAKY    ≈ {leak_slope:+.1f} tok/worker")
        print(f"  斜率比   ≈ {leak_slope/iso_slope:.1f}x  ← 这就是隔离在'装多少'上的省幅(收益侧)")

    # 单次调用上限场景:N 个 worker 全部累积后,supervisor 末次调用的 context
    print("\n== 收尾时 supervisor 末次调用 context(k=N)==")
    print(f"  ISOLATED {rows[-1][1]} tok  vs  LEAKY {rows[-1][2]} tok  ({rows[-1][3]:.1f}x)")
    print("  注:LLM 调用无状态,supervisor 每轮都重发至今全部 worker 信息,")
    print("     故 N 轮累计的 LEAKY 浪费 ≈ Σ_k leaky(k),远比单点差更陡。")


if __name__ == "__main__":
    main()
