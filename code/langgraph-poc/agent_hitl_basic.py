"""Demo 1: 简单 approve/reject - 删笔记前 interrupt 等人审批"""

import sys
import asyncio
from common import model
from langchain_core.runnables import RunnableConfig
from langchain_core.tools import tool
from langgraph.graph import StateGraph, START, END, MessagesState
from langgraph.prebuilt import ToolNode
from langgraph.checkpoint.memory import MemorySaver
from langgraph.types import interrupt, Command  # ⭐ 关键 import

# Mock notes (会随删除变化)
notes = {
    'Python 入门': 'Python 是一门动态类型...',
    'TypeScript 基础': 'TypeScript 在 JS 基础上...',
    'React 状态管理': '局部状态推荐...',
    'Git 工作流': 'Feature Branch 模式...',
    'AI Agent 设计原则': '核心框架由 Planning...',
}


@tool
def list_notes() -> str:
    """列出所有笔记的标题"""
    return ", ".join(notes.keys()) if notes else "(空)"


@tool
def delete_note(title: str) -> str:
    """删除指定标题的笔记。⚠️ 不可恢复操作。"""
    # ⭐ 关键: 在工具内调 interrupt(), 工具会暂停,等人审批
    decision = interrupt({
        "type": "approval",
        "action": "delete_note",
        "title": title,
        "message": f"是否删除笔记 '{title}'? 回复 approve 或 reject"
    })

    # graph 重启后, decision 是 Command(resume=...) 里传入的值
    if decision == "approve":
        if title in notes:
            del notes[title]
            return f"✅ 已删除笔记 '{title}'"
        return f"⚠️ 笔记 '{title}' 不存在"
    else:
        return f"❌ 用户拒绝了删除 '{title}'"


tools = [list_notes, delete_note]
model_with_tools = model.bind_tools(tools)


async def call_llm(state: MessagesState, config: RunnableConfig) -> dict:
    response = await model_with_tools.ainvoke(state["messages"], config)
    return {"messages": [response]}


def should_continue(state: MessagesState) -> str:
    if state["messages"][-1].tool_calls:
        return "tools"
    return END


graph_builder = StateGraph(MessagesState)
graph_builder.add_node("llm", call_llm)
graph_builder.add_node("tools", ToolNode(tools))
graph_builder.add_edge(START, "llm")
graph_builder.add_conditional_edges("llm", should_continue, {"tools": "tools", END: END})
graph_builder.add_edge("tools", "llm")

# ⭐ HITL 硬依赖 checkpointer
checkpointer = MemorySaver()
app = graph_builder.compile(checkpointer=checkpointer)


async def main():
    decision_arg = sys.argv[1] if len(sys.argv) > 1 else "approve"

    thread_id = "demo-1-hitl"
    config = {"configurable": {"thread_id": thread_id}}

    print(f"\n📚 当前笔记: {list(notes.keys())}\n")
    print("━" * 60)
    print("用户: 帮我删除 'Python 入门' 这篇笔记\n")

    # 第 1 阶段: 执行到 interrupt
    result = await app.ainvoke(
        {"messages": [{"role": "user", "content": "帮我删除 'Python 入门' 这篇笔记"}]},
        config=config,
    )

    # ⭐ 检查是否被 interrupt 暂停
    if result.get("__interrupt__"):
        interrupt_value = result["__interrupt__"][0].value
        print(f"⏸️  [Graph 被 interrupt 暂停]")
        print(f"   类型: {interrupt_value['type']}")
        print(f"   动作: {interrupt_value['action']}")
        print(f"   标题: {interrupt_value['title']}")
        print(f"   消息: {interrupt_value['message']}\n")

        # 模拟人做决定 (实际生产里, 这里是 web UI 等人点按钮)
        print(f"👤 [用户决定]: {decision_arg}\n")

        # 第 2 阶段: Resume with Command
        result = await app.ainvoke(Command(resume=decision_arg), config=config)

    print(f"━" * 60)
    print(f"\n💬 Agent 最终回答:")
    print(result["messages"][-1].content)
    print(f"\n📚 当前笔记: {list(notes.keys())}\n")


if __name__ == "__main__":
    asyncio.run(main())