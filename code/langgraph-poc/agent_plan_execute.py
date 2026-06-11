"""C4-1 · Planning 探针:Plan-and-Execute(显式规划模块)

对比对象:agent_graph.py(纯 ReAct,规划隐式埋在 message 流里)。
本图把规划提成一等公民:
  planner  → 产出显式 plan: list[str]               (机制点 1:显式 plan 产物)
  executor → 复用 agent_graph.app 跑【每步】子 ReAct  (机制点 2:plan/execute 解耦)
  replan   → 看已执行结果,决定 END 或重算剩余计划      (机制点 3:replan 循环)

关键工程约束(单一变量 / validate-first):
- 本图最终 state 必须暴露标准 `messages`,run_eval.py 的 extract_* 全靠它读
  (trajectory / step_count / cache_usage / final_answer)。所有节点产生的消息都并入 messages。
- planner/replan 用 with_structured_output,其 raw AIMessage 自带 schema 工具调用,
  若直接并入 messages 会把 "Plan"/"Act" 污染进 tool_trajectory。故只把 usage_metadata
  拷到一条【无 tool_calls 的纯 AIMessage】上:step_count/+token 成本如实反映规划开销,
  trajectory 保持干净(只含真实 5 工具)。
- 不用 Union 结构化输出(DeepSeek 对 anyOf 不友好,呼应坑 7"OpenAI 兼容≠一致"),
  replan 用 flat 的 finished/response/plan 三字段判别。

跑法:
    AGENT_MODULE=agent_plan_execute uv run python run_eval.py
  对照前先用同一份 dataset 重跑 ReAct:  uv run python run_eval.py
"""

import asyncio
import sys
from typing import Annotated, TypedDict

from langchain_core.messages import AIMessage, HumanMessage
from langgraph.graph import StateGraph, START, END
from langgraph.graph.message import add_messages
from pydantic import BaseModel, Field

from common import model
from agent_graph import app as react_executor  # ← 复用项目的 ReAct 作每步执行器(c 确认)

MAX_CYCLES = 6  # 防 replan 不收敛死循环(类比 run_eval 的 RECURSION_LIMIT)


# ===== State:既带 plan-execute 字段,又带 messages(run_eval 契约) =====
class PlanExecute(TypedDict):
    messages: Annotated[list, add_messages]
    input: str
    plan: list[str]
    past_steps: Annotated[list, list.__add__]  # [(step, result), ...]
    response: str


# ===== 结构化输出 schema =====
class Plan(BaseModel):
    """有序执行计划。"""
    steps: list[str] = Field(description="按顺序的步骤,每步一句可独立执行的指令;最后一步执行完应能得出答案")


class Act(BaseModel):
    """replan 的判别结果(flat,不用 Union)。"""
    finished: bool = Field(description="已收集到足够信息可回答用户则 true")
    response: str = Field(default="", description="finished=true 时给用户的最终回答")
    plan: list[str] = Field(default_factory=list, description="finished=false 时,【剩余】还要执行的步骤(不含已完成的)")


planner_model = model.with_structured_output(Plan, include_raw=True)   # validate-first IO 路径 #1
replanner_model = model.with_structured_output(Act, include_raw=True)  # validate-first IO 路径 #2

TOOLS_HINT = "可用工具:list_notes / read_note / search_notes / count_words / get_current_time。"


def _accounting_msg(raw, text: str) -> AIMessage:
    """把规划 LLM 调用的 usage 记进一条无 tool_calls 的纯 AIMessage:
    成本(step_count/token)如实计,trajectory 不被 schema 工具污染。"""
    return AIMessage(content=text, usage_metadata=getattr(raw, "usage_metadata", None))


# ===== 机制点 1:planner —— 产出显式 plan =====
async def plan_step(state: PlanExecute) -> dict:
    user_req = state["messages"][-1].content
    out = await planner_model.ainvoke([
        {"role": "system", "content": f"你是规划器。为用户请求制定简洁分步计划,每步可独立执行,不要多余步骤。{TOOLS_HINT}"},
        {"role": "user", "content": user_req},
    ])
    plan = out["parsed"]
    steps = plan.steps if (plan and plan.steps) else [user_req]  # 解析失败兜底:整请求当单步
    text = "PLAN:\n" + "\n".join(f"{i+1}. {s}" for i, s in enumerate(steps))
    return {"input": user_req, "plan": steps, "messages": [_accounting_msg(out["raw"], text)]}


# ===== 机制点 2:executor —— 每步跑一次子 ReAct(复用 agent_graph) =====
async def execute_step(state: PlanExecute) -> dict:
    current = state["plan"][0]
    done = [s for s, _ in state["past_steps"]]
    task_msg = (f"总目标:{state['input']}\n"
                f"已完成:{done}\n"
                f"现在只执行这一步:{current}")
    sub = await react_executor.ainvoke(
        {"messages": [HumanMessage(content=task_msg)]},
        {"recursion_limit": 25},
    )
    sub_msgs = sub["messages"]
    result = sub_msgs[-1].content
    # 并入子 ReAct 的真实工具调用消息(去掉我们注入的 HumanMessage),让父轨迹看见真 tool_calls
    merged = [m for m in sub_msgs if not isinstance(m, HumanMessage)]
    return {"past_steps": [(current, result)], "messages": merged}


# ===== 机制点 3:replan —— END 或重算剩余计划 =====
async def replan_step(state: PlanExecute) -> dict:
    done = "\n".join(f"- {s} → {str(r)[:200]}" for s, r in state["past_steps"])
    out = await replanner_model.ainvoke([
        {"role": "system", "content": "你是规划器做复盘。依据原始目标/原计划/已执行结果,判断能否回答用户。"
                                       "能则 finished=true 给 response;不能则 finished=false 给【剩余】步骤(不含已完成)。"},
        {"role": "user", "content": f"原始目标:{state['input']}\n原计划:{state['plan']}\n已执行:\n{done}"},
    ])
    act = out["parsed"]
    # 兜底 + 死循环防护:解析失败 / 已达上限 → 强制收尾,用最后一步结果作答
    force_end = (act is None) or act.finished or (len(state["past_steps"]) >= MAX_CYCLES)
    if force_end:
        final = (act.response if act and act.response else
                 (state["past_steps"][-1][1] if state["past_steps"] else ""))
        return {"response": final,
                "messages": [_accounting_msg(out["raw"], "REPLAN: finished"),
                             AIMessage(content=final)]}  # ← messages[-1] = 最终答案,供 extract_final_answer
    return {"plan": act.plan, "messages": [_accounting_msg(out["raw"], f"REPLAN: {act.plan}")]}


def should_end(state: PlanExecute) -> str:
    return END if state.get("response") else "executor"


# ===== 构图 =====
graph = StateGraph(PlanExecute)
graph.add_node("planner", plan_step)
graph.add_node("executor", execute_step)
graph.add_node("replan", replan_step)
graph.add_edge(START, "planner")
graph.add_edge("planner", "executor")
graph.add_edge("executor", "replan")
graph.add_conditional_edges("replan", should_end, {"executor": "executor", END: END})
app = graph.compile()


async def _amain():
    question = sys.argv[1] if len(sys.argv) > 1 else "我所有笔记里字数最多的是哪一篇?"
    print(f"\n>>> 用户问: {question}\n")
    result = await app.ainvoke({"messages": [{"role": "user", "content": question}]},
                               {"recursion_limit": 50})
    print("=" * 60)
    print("plan:", result.get("plan"))
    print("past_steps:")
    for s, r in result.get("past_steps", []):
        print(f"  - {s} → {str(r)[:120]}")
    print("=" * 60)
    print("final:", result.get("response"))


if __name__ == "__main__":
    asyncio.run(_amain())
