"""C1-2 · baseline 对比工具
diff 两份 baseline JSON, 客观呈现 verdict 迁移 / 行为漂移 / 增删。
不自动判定"退化"——判定线要等噪声地板数据出来再画。
用法: python eval/compare_baselines.py <old.json> <new.json>  (在 langgraph-poc/ 根目录)
"""

import json
import sys
from pathlib import Path


def load(path):
    with open(path, encoding="utf-8") as f:
        return json.load(f)


def group_by_task(baseline):
    tasks = {}
    for r in baseline["runs"]:
        tasks.setdefault(r["task_id"], []).append(r)
    return tasks


def summarize(runs):
    verdicts = [r["verdict"] for r in runs]
    n = len(runs)
    n_pass = sum(1 for v in verdicts if v == "pass")
    return {
        "n": n,
        "pass_rate": f"{n_pass}/{n}",
        "verdicts": verdicts,
        "steps": [r["step_count"] for r in runs],
        "trajectories": sorted(set(tuple(r["tool_trajectory"]) for r in runs)),
    }


def fmt_traj(t):
    return ">".join(t) if t else "(none)"


def fmt_traj_set(trajs):
    return " | ".join(fmt_traj(t) for t in trajs)


def verdict_changed(o, n):
    return sorted(o["verdicts"]) != sorted(n["verdicts"])


def behavior_drifted(o, n):
    return (set(o["trajectories"]) != set(n["trajectories"])
            or sorted(o["steps"]) != sorted(n["steps"]))


def main():
    if len(sys.argv) != 3:
        print("用法: python eval/compare_baselines.py <old.json> <new.json>")
        sys.exit(1)

    old_path, new_path = sys.argv[1], sys.argv[2]
    old, new = load(old_path), load(new_path)
    old_tasks, new_tasks = group_by_task(old), group_by_task(new)

    common = sorted(set(old_tasks) & set(new_tasks))
    removed = sorted(set(old_tasks) - set(new_tasks))
    added = sorted(set(new_tasks) - set(old_tasks))

    print("=" * 64)
    print("BASELINE DIFF")
    print(f"  OLD: {Path(old_path).name}  ({old['meta']['timestamp']}, {len(old['runs'])} runs)")
    print(f"  NEW: {Path(new_path).name}  ({new['meta']['timestamp']}, {len(new['runs'])} runs)")
    print("=" * 64)

    verdict_changes, behavior_drifts, stable = [], [], []
    for tid in common:
        o, n = summarize(old_tasks[tid]), summarize(new_tasks[tid])
        if verdict_changed(o, n):
            verdict_changes.append((tid, o, n))
        elif behavior_drifted(o, n):
            behavior_drifts.append((tid, o, n))
        else:
            stable.append(tid)

    # 1. verdict 迁移
    print(f"\n▼ VERDICT 迁移 ({len(verdict_changes)})")
    if not verdict_changes:
        print("  (无)")
    for tid, o, n in verdict_changes:
        if o["n"] > 1 or n["n"] > 1:
            print(f"  [{tid}] {o['pass_rate']} → {n['pass_rate']}  verdicts {o['verdicts']} → {n['verdicts']}")
        else:
            print(f"  [{tid}] {o['verdicts'][0]} → {n['verdicts'][0]}")
        if set(o["trajectories"]) != set(n["trajectories"]):
            print(f"        traj: {fmt_traj_set(o['trajectories'])}  →  {fmt_traj_set(n['trajectories'])}")

    # 2. 行为漂移 (verdict 稳定)
    print(f"\n▼ 行为漂移 — verdict 不变, trajectory/步数变了 ({len(behavior_drifts)})")
    if not behavior_drifts:
        print("  (无)")
    for tid, o, n in behavior_drifts:
        v = o["verdicts"] if o["n"] > 1 else o["verdicts"][0]
        print(f"  [{tid}] verdict={v} 稳定")
        if set(o["trajectories"]) != set(n["trajectories"]):
            print(f"        traj:  {fmt_traj_set(o['trajectories'])}")
            print(f"            →  {fmt_traj_set(n['trajectories'])}")
        if sorted(o["steps"]) != sorted(n["steps"]):
            print(f"        steps: {o['steps']} → {n['steps']}")

    # 3. 稳定
    print(f"\n▼ 完全稳定: {len(stable)}/{len(common)} 个任务")

    # 4. 增删
    if added or removed:
        print(f"\n▼ 任务增删")
        for tid in removed:
            print(f"  - removed: {tid}")
        for tid in added:
            print(f"  + added:   {tid}")
    else:
        print(f"\n▼ 任务增删: 无")

    # 噪声地板读数
    print("\n" + "-" * 64)
    print("噪声地板读数 (本次是零改动重跑):")
    print(f"  verdict 翻转: {len(verdict_changes)} 个  ← 理想是 0; >0 说明该任务单跑结论不可靠")
    print(f"  纯行为漂移:   {len(behavior_drifts)} 个  ← 模型非确定性, 结论未动")
    print(f"  完全稳定:     {len(stable)} 个")


if __name__ == "__main__":
    main()