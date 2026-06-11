"""C5-1 · 多 agent / Subagent 探针:Supervisor 拓扑(真隔离)

承接:
  agent_graph.py        纯 ReAct(单 agent,一条不断增长的共享上下文)
  agent_plan_execute.py C4-1(同一 StateGraph 三 node;planner 静态切步,executor 复用 ReAct,
                        子轨迹【merge 回父】——为喂 eval 契约主动放弃了隔离 = Session 14 说的"上下文污染")
本图:supervisor 动态委派给【独立 context 的专门 subagent】,做真隔离。

三处隔离边界(逐条对照 C4-1 的"假隔离"):
  ① 独立 message history :每个 worker 只收一句自包含 task,在自己的 MessagesState 里跑完整 ReAct,
                          父图不持有其历史(C4-1 的 sub-ReAct 也独立,但那是副产、且被坑 17 想消除)
  ② 独立 system prompt + 工具子集:searcher / reader_counter 各自专门化,各只 bind 自己那部分工具
                          (C4-1 执行器是同一个通用 ReAct,无身份、全工具)
  ③ 结果边界(真隔离):supervisor【这个 LLM】全程只看压缩后的 worker 报告,看不见 worker 原始 tool 轨迹
                          (C4-1 把子轨迹全 merge 进父,supervisor 角色会被污染)

真隔离 vs 可比测量的【解耦】(复刻 C4-1 + C4-2 Finding 4 的认知):
  - 活上下文:supervisor 只喂 worker_reports 摘要 → 隔离落在"喂给 LLM 的内容"这一层,是真的
  - 最终 messages:worker 的真实工具轨迹仍并入 → 只为 run_eval 的 extract_*(trajectory/step/cache)读得到
  - 故这次"合并"是【测量产物】,不破坏隔离——因为 supervisor 从不消费它(同 C4-2 Finding 4:双付是探针产物)
  - C5-2 的隔离探针会量反事实:若 supervisor 真去消费原始轨迹(不压缩),父 context token 涨多少

跑法:
    AGENT_MODULE=agent_multi uv run python run_eval.py
  三方对照:
    uv run python run_eval.py                                 # 单 ReAct
    AGENT_MODULE=agent_plan_execute uv run python run_eval.py # C4-1
    AGENT_MODULE=agent_multi uv run python run_eval.py        # 本图
"""

import asyncio
import sys
from typing import Annotated, TypedDict

from langchain_core.messages import AIMessage, HumanMessage, SystemMessage
from langgraph.graph import StateGraph, START, END, MessagesState
from langgraph.graph.message import add_messages
from langgraph.prebuilt import ToolNode
from pydantic import BaseModel, Field

from common import model, list_notes, search_notes, get_current_time, read_note, count_words

MAX_TURNS = 6  # 防 supervisor 不收敛死循环(类比 C4-1 的 MAX_CYCLES / run_eval 的 RECURSION_LIMIT)


# ===== State:既带 supervisor 编排字段,又带 messages(run_eval 契约 + 测量落点) =====
class MultiAgentState(TypedDict):
    messages: Annotated[list, add_messages]
    input: str                                      # 原始用户请求
    worker_reports: Annotated[list, list.__add__]   # [(worker, task, result)] 压缩报告 —— supervisor 唯一可见的执行信息
    next: str                                       # 路由:searcher / reader_counter / FINISH
    task: str                                       # 派给 worker 的一句话子任务
    final: str                                      # FINISH 时的最终答案


# ===== 工厂:造一个独立 context 的专门 subagent(独立 app) =====
def build_worker(tool_subset: list, system_prompt: str):
    """给定工具子集 + 专属 system prompt,编译出一个独立 ReAct 子图。
    结构与 agent_graph.py 同构(llm↔tools 循环),区别只在:只 bind 子集 + 有专属人设。
    Java 类比:一个工厂,按注入的不同依赖(工具子集)吐出职责单一的 service bean。"""
    model_with_tools = model.bind_tools(tool_subset)

    async def call_llm(state: MessagesState) -> dict:
        msgs = state["messages"]
        # 子 agent 的人设每次都置顶注入,但【不写回 state】:既不漏人设,也不在历史里重复堆 System
        if not msgs or not isinstance(msgs[0], SystemMessage):
            msgs = [SystemMessage(content=system_prompt)] + msgs
        return {"messages": [await model_with_tools.ainvoke(msgs)]}

    def should_continue(state: MessagesState) -> str:
        return "tools" if state["messages"][-1].tool_calls else END

    g = StateGraph(MessagesState)
    g.add_node("llm", call_llm)
    g.add_node("tools", ToolNode(tool_subset))
    g.add_edge(START, "llm")
    g.add_conditional_edges("llm", should_continue, {"tools": "tools", END: END})
    g.add_edge("tools", "llm")
    return g.compile()


# ===== 两个专门 subagent:各自人设 + 各自工具子集(隔离②) =====
SEARCHER_SYS = (
    "你是检索专员(searcher),只负责'查外部状态、不读正文'的活:列目录、按关键词搜、查当前时间。\n"
    "可用工具:list_notes(列所有标题)、search_notes(按关键词搜)、get_current_time(当前时间)。\n"
    "你拿不到也不需要读笔记正文。完成被交代的这一件事后,用一句话回报结果(命中了哪些标题 / 当前时间)。"
)
READER_COUNTER_SYS = (
    "你是阅读统计专员(reader_counter),只负责:读某篇笔记正文、数某段文字字数。\n"
    "可用工具:read_note(按标题读正文)、count_words(数字数)。\n"
    "你拿不到笔记列表——要读哪篇,标题已在交给你的任务里写明。\n"
    "完成后用一句话回报结果(读到的要点 / 字数)。"
)

searcher_app = build_worker([list_notes, search_notes, get_current_time], SEARCHER_SYS)
reader_counter_app = build_worker([read_note, count_words], READER_COUNTER_SYS)
WORKERS = {"searcher": searcher_app, "reader_counter": reader_counter_app}


# ===== supervisor 的路由 schema(flat,不用 Union —— 绕 DeepSeek anyOf 坑 7) =====
class Route(BaseModel):
    """supervisor 每轮的路由决策。"""
    next: str = Field(description="下一步:'searcher' 或 'reader_counter' 或 'FINISH'(信息已够,收尾作答)")
    task: str = Field(default="", description="next 是 worker 时,交给它的【自包含】一句话子任务(worker 看不到对话,标题/关键词要写全)")
    final: str = Field(default="", description="next='FINISH' 时给用户的最终回答")


supervisor_model = model.with_structured_output(Route, include_raw=True)  # validate-first(同 C4-1)

SUPERVISOR_SYS = (
    "你是协调者(supervisor)。你不亲自调任何工具,只把活拆给两个专员,最后汇总作答。\n"
    "- searcher:列目录、按关键词搜、查当前时间。\n"
    "- reader_counter:读某篇笔记正文、数字数。它拿不到笔记列表,派活时标题要写清楚。\n"
    "每轮依据【原始请求】和【已有专员报告】决定:派 searcher、派 reader_counter,还是 FINISH。\n"
    "信息够回答时务必 FINISH,别无谓多派。委派任务必须自包含(专员看不到对话,也看不见彼此过程)。"
)


def _accounting_msg(raw, text: str) -> AIMessage:
    """把 supervisor 路由调用的 usage 记进一条【无 tool_calls 的纯 AIMessage】:
    成本(step_count/token)如实计入,但 trajectory 不被路由 schema 的工具调用污染(同 C4-1)。"""
    return AIMessage(content=text, usage_metadata=getattr(raw, "usage_metadata", None))


# ===== supervisor 节点:动态路由 / 收尾 =====
async def supervisor_step(state: MultiAgentState) -> dict:
    user_req = state.get("input") or state["messages"][0].content
    reports = "\n".join(f"- {w} 执行「{t}」→ {r}" for w, t, r in state["worker_reports"]) \
        or "(还没有任何专员报告)"
    out = await supervisor_model.ainvoke([
        {"role": "system", "content": SUPERVISOR_SYS},
        {"role": "user", "content": f"用户原始请求:{user_req}\n\n已有专员报告:\n{reports}\n\n请决定下一步。"},
    ])
    route = out["parsed"]
    turns = len(state["worker_reports"])

    # 兜底 + 死循环防护:解析失败 / 达上限 → 强制收尾
    if route is None or turns >= MAX_TURNS:
        final = (route.final if route and route.final else
                 (state["worker_reports"][-1][2] if state["worker_reports"] else "抱歉,无法完成该请求。"))
        return {"input": user_req, "next": "FINISH", "final": final,
                "messages": [_accounting_msg(out["raw"], "SUPERVISOR: 强制收尾"),
                             AIMessage(content=final)]}

    if route.next == "FINISH":
        return {"input": user_req, "next": "FINISH", "final": route.final,
                "messages": [_accounting_msg(out["raw"], "SUPERVISOR: FINISH"),
                             AIMessage(content=route.final)]}  # messages[-1]=最终答案,供 extract_final_answer

    return {"input": user_req, "next": route.next, "task": route.task,
            "messages": [_accounting_msg(out["raw"], f"SUPERVISOR → {route.next}: {route.task}")]}


# ===== worker 节点:钻进对应 subagent 的独立 context 跑一趟(隔离①③) =====
async def worker_step(state: MultiAgentState) -> dict:
    worker_name = state["next"]
    task = state["task"]
    sub_app = WORKERS[worker_name]

    # ① 独立 message history:worker 只收这一句自包含 task,全新上下文,不继承父对话
    sub = await sub_app.ainvoke(
        {"messages": [HumanMessage(content=task)]},
        {"recursion_limit": 25},
    )
    sub_msgs = sub["messages"]
    result = sub_msgs[-1].content

    # ③ 结果边界:压缩报告进 worker_reports(supervisor 唯一可见的执行信息);
    #    worker 真实工具轨迹并入 messages —— 仅供 run_eval 读,【绝不回喂 supervisor】(测量解耦)
    worker_traj = [m for m in sub_msgs if not isinstance(m, HumanMessage)]
    return {
        "worker_reports": [(worker_name, task, result)],
        "messages": worker_traj,
    }


def route_after_supervisor(state: MultiAgentState) -> str:
    # FINISH(或异常 next)→ END;合法 worker → worker。next in WORKERS 的判断顺带防 KeyError
    return "worker" if state["next"] in WORKERS else END


# ===== 构图 =====
graph = StateGraph(MultiAgentState)
graph.add_node("supervisor", supervisor_step)
graph.add_node("worker", worker_step)
graph.add_edge(START, "supervisor")
graph.add_conditional_edges("supervisor", route_after_supervisor, {"worker": "worker", END: END})
graph.add_edge("worker", "supervisor")  # ⭐ worker → supervisor,这条边就是"动态委派循环"
app = graph.compile()


async def _amain():
    question = sys.argv[1] if len(sys.argv) > 1 else "AI Agent 设计原则那篇笔记有多少字?"
    print(f"\n>>> 用户问: {question}\n")
    result = await app.ainvoke(
        {"messages": [{"role": "user", "content": question}]},
        {"recursion_limit": 50},
    )
    print("=" * 60)
    print("worker_reports(supervisor 可见的全部执行信息):")
    for w, t, r in result.get("worker_reports", []):
        print(f"  - [{w}] {t} → {str(r)[:100]}")
    print("=" * 60)
    print("final:", result.get("final"))
    print("\n父图 messages 里的真实工具轨迹(仅供测量,supervisor 看不到):")
    for m in result["messages"]:
        if isinstance(m, AIMessage) and getattr(m, "tool_calls", None):
            for tc in m.tool_calls:
                print(f"  · {tc['name']}")


if __name__ == "__main__":
    asyncio.run(_amain())
