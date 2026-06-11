"""Demo 3: graph-level 审批节点 - 统一拦截危险工具(production 模式)"""

import sys
import asyncio
from common import model
from langchain_core.runnables import RunnableConfig
from langchain_core.messages import ToolMessage
from langchain_core.tools import tool
from langgraph.graph import StateGraph, START, END, MessagesState
from langgraph.prebuilt import ToolNode
from langgraph.checkpoint.memory import MemorySaver
from langgraph.types import interrupt, Command

notes = {
    'Python 入门': 'Python 是一门动态类型的解释型语言。',
    'TypeScript 基础': 'TypeScript 在 JS 基础上引入了静态类型系统。',
    'React 状态管理': '局部状态推荐 useState 或 useReducer。',
    'Git 工作流': 'Feature Branch 模式。',
}

# ⭐ 危险工具清单 - 集中管理
DANGEROUS_TOOLS = {"delete_note", "update_note"}


# 工具保持纯净 - 不含任何 interrupt 逻辑
@tool
def list_notes() -> str:
    """列出所有笔记的标题"""
    return ", ".join(notes.keys()) if notes else "(空)"


@tool
def read_note(title: str) -> str:
    """读取指定笔记的内容"""
    if title not in notes:
        return f"Error: 笔记 '{title}' 不存在"
    return notes[title]


@tool
def delete_note(title: str) -> str:
    """删除指定笔记。⚠️ 不可恢复。"""
    if title not in notes:
        return f"Error: 笔记 '{title}' 不存在"
    del notes[title]
    return f"✅ 已删除笔记 '{title}'"


tools = [list_notes, read_note, delete_note]
model_with_tools = model.bind_tools(tools)


async def call_llm(state: MessagesState, config: RunnableConfig) -> dict:
    response = await model_with_tools.ainvoke(state["messages"], config)
    return {"messages": [response]}


def route_after_llm(state: MessagesState) -> str:
    """⭐ 路由: 决定 llm 之后去哪个节点"""
    last_msg = state["messages"][-1]
    if not last_msg.tool_calls:
        return END
    # 检查 tool_calls 里有没有危险工具
    has_dangerous = any(tc["name"] in DANGEROUS_TOOLS for tc in last_msg.tool_calls)
    if has_dangerous:
        return "approval"   # 危险 → 先审批
    return "tools"          # 全是安全工具 → 直接执行


def approval_node(state: MessagesState) -> Command:
    """⭐ 统一审批节点 - 拦截危险工具调用"""
    last_msg = state["messages"][-1]
    tool_calls = last_msg.tool_calls

    # interrupt 暂停, 展示所有待审批的工具调用
    decision = interrupt({
        "type": "batch_approval",
        "tool_calls": [
            {"name": tc["name"], "args": tc["args"]} for tc in tool_calls
        ],
        "count": len(tool_calls),
        "message": "审批以上工具调用, 回复 approve 或 reject"
    })

    if decision == "approve":
        # ⭐ Command 动态路由: 批准 → 去 tools 节点执行
        return Command(goto="tools")
    else:
        # ⭐ 拒绝: 为每个 tool_call 注入拒绝 ToolMessage, 路由回 llm
        # (LangGraph 要求每个 tool_call 都要有对应 ToolMessage)
        reject_msgs = [
            ToolMessage(
                content=f"❌ 用户拒绝执行 {tc['name']}({tc['args']})",
                tool_call_id=tc["id"],
                name=tc["name"],
            )
            for tc in tool_calls
        ]
        return Command(goto="llm", update={"messages": reject_msgs})


graph_builder = StateGraph(MessagesState)
graph_builder.add_node("llm", call_llm)
graph_builder.add_node("approval", approval_node)
graph_builder.add_node("tools", ToolNode(tools))
graph_builder.add_edge(START, "llm")
# ⭐ 三向路由: END / approval / tools
graph_builder.add_conditional_edges(
    "llm", route_after_llm,
    {"approval": "approval", "tools": "tools", END: END}
)
graph_builder.add_edge("tools", "llm")
# 注意: approval 节点不需要 add_edge, 它用 Command(goto=...) 自己决定去向

checkpointer = MemorySaver()
app = graph_builder.compile(checkpointer=checkpointer)


async def main():
    # 场景: "list" = 安全工具(不审批) / "delete" = 危险工具(审批)
    scenario = sys.argv[1] if len(sys.argv) > 1 else "delete"
    decision_arg = sys.argv[2] if len(sys.argv) > 2 else "approve"

    thread_id = f"demo-3-{scenario}"
    config = {"configurable": {"thread_id": thread_id}}

    if scenario == "list":
        question = "我有哪些笔记?"
    else:
        question = "帮我删除 'Git 工作流' 这篇笔记"

    print(f"\n📚 当前笔记: {list(notes.keys())}")
    print("━" * 60)
    print(f"用户: {question}\n")

    result = await app.ainvoke(
        {"messages": [{"role": "user", "content": question}]},
        config=config,
    )

    # 检查 interrupt
    if result.get("__interrupt__"):
        iv = result["__interrupt__"][0].value
        print(f"⏸️  [审批节点 interrupt] —— 共 {iv['count']} 个工具调用待审批")
        for tc in iv["tool_calls"]:
            print(f"   • {tc['name']}({tc['args']})")
        print(f"\n👤 [用户决定]: {decision_arg}\n")

        result = await app.ainvoke(Command(resume=decision_arg), config=config)
    else:
        print("✅ [安全工具,无需审批,直接执行]\n")

    print("━" * 60)
    print(f"\n💬 Agent 最终回答:")
    print(result["messages"][-1].content)
    print(f"\n📚 当前笔记: {list(notes.keys())}\n")


if __name__ == "__main__":
    asyncio.run(main())