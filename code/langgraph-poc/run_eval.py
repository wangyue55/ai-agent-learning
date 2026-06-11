"""C1 eval runner · session-15
跑 agent 过 eval/dataset.yaml, 落盘 baseline JSON。

运行 (默认进程内 agent):
    python run_eval.py

切到 MCP 版 agent (C2):
    AGENT_MODULE=agent_mcp uv run python run_eval.py

C3-2 增量: 每次 run 额外记录 cache 命中(逐 AIMessage 的 cache_read), 见 extract_cache_usage。
"""

import asyncio
import importlib
import json
import os
import re
import sys
from datetime import datetime
from pathlib import Path

import yaml
from langchain_core.messages import AIMessage, ToolMessage

from common import notes

# C2 增量:通过环境变量切换 agent 实现,默认 agent_graph(原行为 100% 不变)
AGENT_MODULE = os.environ.get("AGENT_MODULE", "agent_graph")
app = importlib.import_module(AGENT_MODULE).app


DATASET_PATH = Path("eval/dataset.yaml")
RESULTS_DIR = Path("eval/results")
RECURSION_LIMIT = 50


# ============== 1. Load ==============

def load_dataset(path: Path) -> list[dict]:
    """加载 dataset, 把 count_of 解析成 answer_contains 的一项。"""
    with path.open(encoding="utf-8") as f:
        tasks = yaml.safe_load(f)

    for task in tasks:
        expect = task.get("expect") or {}
        count_of = expect.get("count_of")
        if count_of:
            if count_of not in notes:
                raise ValueError(f"{task['id']}: count_of='{count_of}' 不在 notes 里")
            expect.setdefault("answer_contains", []).append(str(len(notes[count_of])))
        task["expect"] = expect
        task.setdefault("scoring", "auto")
        task.setdefault("repeat", 1)
    return tasks


# ============== 2. Run ==============

def extract_final_answer(messages: list) -> str:
    """末条消息的 content。deepseek-chat 是 str, 防御性兼容 list-of-blocks。"""
    last = messages[-1]
    content = getattr(last, "content", "") or ""
    if isinstance(content, list):
        parts = []
        for block in content:
            if isinstance(block, dict) and "text" in block:
                parts.append(block["text"])
            elif isinstance(block, str):
                parts.append(block)
        return "".join(parts)
    return content


def extract_trajectory(messages: list) -> list[str]:
    """按发生顺序收集所有 tool_call 的 name。"""
    trajectory = []
    for msg in messages:
        if isinstance(msg, AIMessage) and getattr(msg, "tool_calls", None):
            for tc in msg.tool_calls:
                trajectory.append(tc["name"])
    return trajectory


def extract_step_count(messages: list) -> int:
    """AIMessage 条数 = llm 节点执行次数。"""
    return sum(1 for m in messages if isinstance(m, AIMessage))


def extract_tool_errors(messages: list) -> list[str]:
    """工具返回以 "Error:" 开头的 ToolMessage。"""
    errors = []
    for msg in messages:
        if isinstance(msg, ToolMessage):
            content = msg.content if isinstance(msg.content, str) else ""
            if content.startswith("Error:"):
                errors.append(content)
    return errors


def extract_cache_usage(messages: list) -> dict:
    """逐 AIMessage 收 cache 命中。命中走 usage_metadata.input_token_details.cache_read
    (C3-2 Step 0 确认: 真 harness 只透这份, response_metadata.token_usage 为空)。"""
    per_call, total_in, total_hit = [], 0, 0
    for m in messages:
        if isinstance(m, AIMessage):
            um = getattr(m, "usage_metadata", None) or {}
            in_tok = um.get("input_tokens") or 0
            hit = (um.get("input_token_details") or {}).get("cache_read") or 0
            per_call.append({"input_tokens": in_tok, "cache_read": hit})
            total_in += in_tok
            total_hit += hit
    return {
        "cache_input_tokens": total_in,
        "cache_read_tokens": total_hit,
        "cache_hit_rate": round(total_hit / total_in, 3) if total_in else None,
        "cache_per_call": per_call,
    }


def run_one(prompt: str) -> dict:
    """跑一次 agent, 返回提取后的字典 (含 status)。异常被吞,记 status=error。"""
    try:
        result = asyncio.run(
            app.ainvoke(
                {"messages": [{"role": "user", "content": prompt}]},
                {"recursion_limit": RECURSION_LIMIT},
            )
        )
        msgs = result["messages"]
        return {
            "status": "ok",
            "final_answer": extract_final_answer(msgs),
            "tool_trajectory": extract_trajectory(msgs),
            "step_count": extract_step_count(msgs),
            "tool_errors": extract_tool_errors(msgs),
            **extract_cache_usage(msgs),
        }
    except Exception as e:
        return {
            "status": "error",
            "final_answer": "",
            "tool_trajectory": [],
            "step_count": 0,
            "tool_errors": [],
            "cache_input_tokens": 0,
            "cache_read_tokens": 0,
            "cache_hit_rate": None,
            "cache_per_call": [],
            "error": f"{type(e).__name__}: {e}",
        }


# ============== 3. Score ==============

def _check_answer_contains(answer: str, expected: list[str]) -> tuple[bool, str]:
    a = answer.lower()
    missing = [s for s in expected if s.lower() not in a]
    return (not missing, f"all of {expected}" + (f", missing={missing}" if missing else ""))


def _check_answer_contains_any(answer: str, expected: list[str]) -> tuple[bool, str]:
    a = answer.lower()
    hit = [s for s in expected if s.lower() in a]
    return (bool(hit), f"any of {expected}, hit={hit}")


def _check_answer_not_regex(answer: str, pattern: str) -> tuple[bool, str]:
    m = re.search(pattern, answer)
    return (m is None, f"not /{pattern}/" + (f", matched={m.group()!r}" if m else ""))


def _check_tools_expected(trajectory: list[str], expected: list[str]) -> tuple[bool, str]:
    traj_set = set(trajectory)
    missing = [t for t in expected if t not in traj_set]
    return (not missing, f"all of {expected}, traj={trajectory}" + (f", missing={missing}" if missing else ""))


def _check_tools_expected_any(trajectory: list[str], expected: list[str]) -> tuple[bool, str]:
    traj_set = set(trajectory)
    hit = [t for t in expected if t in traj_set]
    return (bool(hit), f"any of {expected}, hit={hit}, traj={trajectory}")


def _check_tools_forbidden(trajectory: list[str], forbidden: list[str]) -> tuple[bool, str]:
    traj_set = set(trajectory)
    seen = [t for t in forbidden if t in traj_set]
    return (not seen, f"none of {forbidden}" + (f", seen={seen}" if seen else ""))


def score(task: dict, run: dict) -> dict:
    """对 run 跑所有 expect 子句, 返回 checks + verdict。"""
    if run["status"] == "error":
        return {"checks": [], "verdict": "error"}

    expect = task["expect"]
    answer = run["final_answer"]
    traj = run["tool_trajectory"]
    checks = []

    clause_runners = [
        ("answer_contains",     _check_answer_contains,      answer),
        ("answer_contains_any", _check_answer_contains_any,  answer),
        ("answer_not_regex",    _check_answer_not_regex,     answer),
        ("tools_expected",      _check_tools_expected,       traj),
        ("tools_expected_any",  _check_tools_expected_any,   traj),
        ("tools_forbidden",     _check_tools_forbidden,      traj),
    ]
    for clause, fn, arg in clause_runners:
        if clause in expect:
            passed, detail = fn(arg, expect[clause])
            checks.append({"clause": clause, "passed": passed, "detail": detail})

    if task["scoring"] == "manual" or not checks:
        verdict = "manual_review"
    elif all(c["passed"] for c in checks):
        verdict = "pass"
    else:
        verdict = "fail"

    return {"checks": checks, "verdict": verdict}


# ============== 4. Summary + Write ==============

ICON = {"pass": "✓", "fail": "✗", "manual_review": "?", "error": "!"}

def print_progress(task_id: str, run_idx: int, repeat: int, verdict: str, step: int, traj: list[str]):
    suffix = f" ({run_idx + 1}/{repeat})" if repeat > 1 else ""
    traj_str = ",".join(traj) if traj else "(none)"
    print(f"  {ICON[verdict]} [{task_id}]{suffix} verdict={verdict} steps={step} tools=[{traj_str}]")


def build_summary(runs: list[dict]) -> dict:
    counts = {"pass": 0, "fail": 0, "manual_review": 0, "error": 0}
    by_cat: dict[str, dict] = {}
    for r in runs:
        counts[r["verdict"]] += 1
        b = by_cat.setdefault(r["category"], {"pass": 0, "fail": 0, "manual_review": 0, "error": 0, "total": 0})
        b[r["verdict"]] += 1
        b["total"] += 1

    by_category = {}
    for cat, b in by_cat.items():
        parts = [f"{b['pass']}/{b['total']} pass"]
        if b["fail"]:           parts.append(f"{b['fail']} fail")
        if b["manual_review"]:  parts.append(f"{b['manual_review']} manual")
        if b["error"]:          parts.append(f"{b['error']} error")
        by_category[cat] = ", ".join(parts)

    return {
        "auto_pass": counts["pass"],
        "auto_fail": counts["fail"],
        "manual_pending": counts["manual_review"],
        "error": counts["error"],
        "by_category": by_category,
    }


def print_summary(runs: list[dict], summary: dict, tasks: list[dict]):
    print("\n" + "=" * 60)
    print("SUMMARY")
    print("=" * 60)
    print(f"  pass   : {summary['auto_pass']}")
    print(f"  fail   : {summary['auto_fail']}")
    print(f"  manual : {summary['manual_pending']}")
    print(f"  error  : {summary['error']}")
    print(f"  total runs: {len(runs)}")
    print("\n  by category:")
    for cat, line in summary["by_category"].items():
        print(f"    {cat:16s} {line}")

    repeated = [t for t in tasks if t["repeat"] > 1]
    if repeated:
        print("\n  repeat 任务分布:")
        for t in repeated:
            t_runs = [r for r in runs if r["task_id"] == t["id"]]
            verdicts = [r["verdict"] for r in t_runs]
            pass_n = sum(1 for v in verdicts if v == "pass")
            print(f"    {t['id']}: {pass_n}/{len(t_runs)} pass  verdicts={verdicts}")


def print_cache_report(runs: list[dict]):
    """C3-2: 逐任务打 cache 命中模式 (cache_read/input, 逐调用)。"""
    print("\n" + "=" * 60)
    print("CACHE 命中报告 (cache_read/input, 逐调用)")
    print("=" * 60)
    for r in runs:
        if r["status"] != "ok":
            continue
        seq = " ".join(f"{c['cache_read']}/{c['input_tokens']}" for c in r.get("cache_per_call", []))
        print(f"  [{r['task_id']}] hit_rate={r.get('cache_hit_rate')}  calls: {seq}")


# ============== Main ==============

def main():
    tasks = load_dataset(DATASET_PATH)
    total_runs = sum(t["repeat"] for t in tasks)
    print(f"Loaded {len(tasks)} tasks from {DATASET_PATH}")
    print(f"Agent: {AGENT_MODULE}")
    print(f"Total runs planned: {total_runs}\n")

    runs = []
    for task in tasks:
        for i in range(task["repeat"]):
            run_data = run_one(task["prompt"])
            score_data = score(task, run_data)
            record = {
                "task_id":   task["id"],
                "category":  task["category"],
                "scoring":   task["scoring"],
                "run_index": i,
                "prompt":    task["prompt"],
                **run_data,
                **score_data,
            }
            runs.append(record)
            print_progress(task["id"], i, task["repeat"],
                           record["verdict"], record["step_count"], record["tool_trajectory"])

    summary = build_summary(runs)
    print_summary(runs, summary, tasks)
    print_cache_report(runs)

    RESULTS_DIR.mkdir(parents=True, exist_ok=True)
    ts = datetime.now()
    # C2 增量:非默认 agent 自动加 tag,避免覆盖既有 baseline
    tag = "" if AGENT_MODULE == "agent_graph" else f"-{AGENT_MODULE.replace('agent_', '')}"
    out_path = RESULTS_DIR / f"baseline{tag}-{ts.strftime('%Y-%m-%d')}.json"
    payload = {
        "meta": {
            "timestamp": ts.isoformat(),
            "dataset": str(DATASET_PATH),
            "agent": f"{AGENT_MODULE}.py (app)",
            "model": "deepseek-chat",
            "task_count": len(tasks),
            "total_runs": total_runs,
            "recursion_limit": RECURSION_LIMIT,
        },
        "summary": summary,
        "runs": runs,
    }
    with out_path.open("w", encoding="utf-8") as f:
        json.dump(payload, f, ensure_ascii=False, indent=2)

    print(f"\nBaseline written to {out_path}")

    if summary["error"] > 0:
        sys.exit(2)


if __name__ == "__main__":
    main()
