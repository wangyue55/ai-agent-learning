"""C5-2 Step 0 · harvest 一次真跑的 worker 数据,给隔离探针喂【真实 token 量级】。

为什么单独一步:probe 要量"supervisor 看压缩报告 vs 看完整轨迹"的 context 差,
关键 token 沉没点是 read_note 吐回的【整篇笔记正文】——必须用真数据,合成会假。

跑法(在 code/langgraph-poc/ 下):
    uv run python harvest_isolation.py
产出:eval/results/harvest-isolation.json
    {
      "task": "...",
      "workers": [
        {"name","task","report",            # ISOLATED 侧:supervisor 真隔离时看到的一行报告
         "trajectory_text"},                 # LEAKY 侧:完整 worker 轨迹拍平成文本(含工具入参/笔记正文)
        ...
      ]
    }
随后 probe_isolation.py 读它,在 worker 累积数 k=1..N 上量两版 supervisor context 的 input_tokens。
"""

import asyncio
import json
from pathlib import Path

from langchain_core.messages import AIMessage, HumanMessage, ToolMessage

from agent_multi import searcher_app, reader_counter_app, WORKERS, SUPERVISOR_SYS  # noqa: F401

# 用 heavy 任务:它会 spin up 多个 worker,且每个 reader_counter 轨迹含整篇笔记正文 → 累积曲线够长、量级真
TASK = "把我所有笔记按字数从少到多排个序"

OUT = Path("eval/results/harvest-isolation.json")


def flatten_trajectory(sub_msgs: list) -> str:
    """把一个 worker 子 ReAct 的完整轨迹拍平成【supervisor 在 LEAKY 模式会真读到的文本】:
    每个 AIMessage 的 content + 它发起的 tool_calls(名字+入参),每个 ToolMessage 的完整返回。
    这就是不隔离时灌进 supervisor 上下文的东西——read_note 的整篇正文在此处膨胀。"""
    parts = []
    for m in sub_msgs:
        if isinstance(m, HumanMessage):
            continue  # 注入给 worker 的 task,supervisor 已另行知道,不算泄漏增量
        if isinstance(m, AIMessage):
            if m.content:
                parts.append(f"[worker.assistant] {m.content}")
            for tc in (m.tool_calls or []):
                parts.append(f"[worker.tool_call] {tc['name']}({json.dumps(tc['args'], ensure_ascii=False)})")
        elif isinstance(m, ToolMessage):
            parts.append(f"[worker.tool_result] {m.content}")
    return "\n".join(parts)


async def run_worker(name: str, task: str) -> dict:
    sub = await WORKERS[name].ainvoke(
        {"messages": [HumanMessage(content=task)]},
        {"recursion_limit": 25},
    )
    sub_msgs = sub["messages"]
    return {
        "name": name,
        "task": task,
        "report": sub_msgs[-1].content,                 # ISOLATED 侧
        "trajectory_text": flatten_trajectory(sub_msgs), # LEAKY 侧
    }


async def _amain():
    # 手工排一串真实委派(模拟 supervisor 对 T3-03 的典型拆解:先 list,再逐篇 read+count),
    # 目的只是 harvest 出【真实量级】的 worker 数据,不追求复刻 supervisor 当次的具体路由。
    titles = ["Python 入门", "TypeScript 基础", "React 状态管理", "Git 工作流", "AI Agent 设计原则"]
    plan = [("searcher", "列出所有笔记的标题")]
    plan += [("reader_counter", f"读「{t}」正文并统计字数") for t in titles]

    workers = []
    for name, task in plan:
        print(f"  harvest [{name}] {task} ...")
        workers.append(await run_worker(name, task))

    OUT.parent.mkdir(parents=True, exist_ok=True)
    OUT.write_text(json.dumps({"task": TASK, "workers": workers}, ensure_ascii=False, indent=2),
                   encoding="utf-8")

    # 落盘后顺手打个体量预览(字符数,非 token,只给直觉)
    print("\n== harvest 完成,各 worker 体量预览(字符数)==")
    for w in workers:
        print(f"  [{w['name']:14s}] report={len(w['report']):4d}  trajectory={len(w['trajectory_text']):5d}  "
              f"比值≈{len(w['trajectory_text'])/max(len(w['report']),1):.1f}x")
    print(f"\nwritten to {OUT}")


if __name__ == "__main__":
    asyncio.run(_amain())
