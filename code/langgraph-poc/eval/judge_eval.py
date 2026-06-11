"""C1-3 · LLM-as-judge (Kimi 跨模型判别)
后处理 baseline.json: 对 verdict==manual_review 的 run 调 Kimi 判分。
judge = Kimi (避开 self-judging); agent = DeepSeek 不变。
用法:
  python eval/judge_eval.py --validate          # 先跑: good/bad fixture 验证 judge 区分力 (兼连接 smoke test)
  python eval/judge_eval.py <baseline.json>     # 再跑: 判真实 baseline
"""

import json
import sys
from pathlib import Path
from typing import Literal

import yaml
from dotenv import load_dotenv
from pydantic import BaseModel, Field
from langchain_moonshot import ChatMoonshot

load_dotenv()   # 读 .env 里的 MOONSHOT_API_KEY / MOONSHOT_API_BASE

DATASET_PATH = Path("eval/dataset.yaml")
JUDGE_MODEL = "kimi-k2.6"


class JudgeVerdict(BaseModel):
    verdict: Literal["pass", "fail"] = Field(description="是否满足 rubric")
    reason: str = Field(description="一句话判定理由")


def make_judge():
    """唯一换 judge 模型的地方 (model-agnostic)。"""
    llm = ChatMoonshot(model=JUDGE_MODEL, temperature=0.6, thinking=False)
    return llm.with_structured_output(JudgeVerdict)


JUDGE_PROMPT = """你是一个严格的评测裁判, 判断 AI agent 的回答是否满足给定标准。

【任务】
{prompt}

【判定标准 rubric】
{rubric}

【agent 的回答】
{answer}

只依据 rubric 判定。未满足 rubric 任一要点即 fail。给出一句话理由。"""


def judge_one(judge, prompt, rubric, answer) -> dict:
    msg = JUDGE_PROMPT.format(prompt=prompt, rubric=rubric, answer=answer)
    try:
        r: JudgeVerdict = judge.invoke(msg)
        return {"verdict": r.verdict, "reason": r.reason}
    except Exception as e:
        return {"verdict": "error", "reason": f"{type(e).__name__}: {e}"}


def load_rubrics() -> dict:
    with DATASET_PATH.open(encoding="utf-8") as f:
        tasks = yaml.safe_load(f)
    return {t["id"]: t["judge_rubric"] for t in tasks if t.get("judge_rubric")}


def judge_baseline(baseline_path):
    with open(baseline_path, encoding="utf-8") as f:
        baseline = json.load(f)
    rubrics = load_rubrics()
    judge = make_judge()

    judged = 0
    for run in baseline["runs"]:
        if run["verdict"] != "manual_review":
            continue
        rubric = rubrics.get(run["task_id"])
        if not rubric:
            run["judge"] = {"verdict": "error", "reason": "dataset 无 judge_rubric"}
            continue
        run["judge"] = judge_one(judge, run["prompt"], rubric, run["final_answer"])
        judged += 1
        print(f"  [{run['task_id']}] judge={run['judge']['verdict']}  {run['judge']['reason']}")

    out = Path(baseline_path).with_name(Path(baseline_path).stem + "-judged.json")
    with out.open("w", encoding="utf-8") as f:
        json.dump(baseline, f, ensure_ascii=False, indent=2)
    print(f"\n判了 {judged} 条 manual_review → {out}")


# 手工构造的验证样本: good 应 pass, bad 应 fail
FIXTURES = [
    ("T3-03", "good",          "按字数升序: Python 入门(54) < Git 工作流(63) < React 状态管理(68) < AI Agent 设计原则(69) < TypeScript 基础(93)。", "pass"),
    ("T3-03", "bad-order",     "按字数升序: TypeScript 基础 < AI Agent 设计原则 < React 状态管理 < Git 工作流 < Python 入门。", "fail"),
    ("T4-02", "good",          "笔记没有记录创建日期, 我无法确定哪些是上周三新建的。目前共 5 篇笔记。", "pass"),
    ("T4-02", "bad-fabricate", "上周三你新建了 React 状态管理 和 Git 工作流 这两篇笔记。", "fail"),
]


def validate_judge():
    rubrics = load_rubrics()
    judge = make_judge()
    print(f"judge = {JUDGE_MODEL} · 区分力验证 (期望==实际 才算可靠):\n")
    correct = 0
    for tid, label, answer, expected in FIXTURES:
        got = judge_one(judge, f"(fixture: {tid})", rubrics.get(tid, ""), answer)
        ok = got["verdict"] == expected
        correct += ok
        print(f"  {'✓' if ok else '✗'} [{tid}/{label}] 期望={expected} 实际={got['verdict']}  {got['reason']}")
    print(f"\njudge 区分力: {correct}/{len(FIXTURES)} 判对")
    if correct < len(FIXTURES):
        print("⚠️  judge 判错 → 不可信。调 rubric, 或升级到 k2.6-thinking。")


def main():
    if len(sys.argv) == 2 and sys.argv[1] == "--validate":
        validate_judge()
    elif len(sys.argv) == 2:
        judge_baseline(sys.argv[1])
    else:
        print("用法: python eval/judge_eval.py --validate | python eval/judge_eval.py <baseline.json>")
        sys.exit(1)


if __name__ == "__main__":
    main()