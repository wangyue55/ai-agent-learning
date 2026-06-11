"""Demo 2: edit pattern - 人在 interrupt 时编辑 model 的工具参数"""

import sys
import asyncio
from common import model
from langchain_core.runnables import RunnableConfig
from langchain_core.tools import tool
from langgraph.graph import StateGraph, START, END, MessagesState
from langgraph.prebuilt import ToolNode
from langgraph.checkpoint.memory import MemorySaver
from langgraph.types import interrupt, Command

notes = {
    'Python 入门': 'Python 是一门动态类型的解释型语言。',
    'TypeScript 基础': 'TypeScript 在 JS 基础上引入了静态类型系统。',
    'React 状态管理': '局部状态推荐 useState 或 useReducer。',
}


@tool
def read_note(title: str) -> str:
    """读取指定笔记的内容"""
    if title not in notes:
        return f"Error: 笔记 '{title}' 不存在"
    return notes[title]


@tool
def update_note(title: str, new_content: str) -> str:
    """更新笔记内容(覆盖)。⚠️ 旧内容不可恢复。"""
    # ⭐ Edit pattern: 人可以 approve / reject / 提供新内容
    decision = interrupt({
        "type": "edit_review",
        "action": "update_note",
        "title": title,
        "proposed_content": new_content,
        "message": "审批方式: 回复 'approve' / 'reject' / 或直接给出修改后的内容"
    })

    if decision == "reject":
        return f"❌ 用户拒绝了更新 '{title}'"
    elif decision == "approve":
        notes[title] = new_content
        return f"✅ 已用 model 提议的内容更新 '{title}'"
    else:
        # decision 是用户编辑后的新内容
        notes[title] = decision
        return f"✅ 已用用户编辑后的内容更新 '{title}': {decision[:50]}..."


tools = [read_note, update_note]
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

checkpointer = MemorySaver()
app = graph_builder.compile(checkpointer=checkpointer)


async def main():
    # 命令行参数: approve / reject / 或一段新内容
    user_decision = sys.argv[1] if len(sys.argv) > 1 else "approve"

    thread_id = "demo-2-edit"
    config = {"configurable": {"thread_id": thread_id}}

    print(f"\n📚 当前 'Python 入门' 内容: {notes['Python 入门']}\n")
    print("━" * 60)
    print("用户: 帮我更新 'Python 入门' 笔记, 加上'核心数据结构: list/dict/tuple/set'\n")

    # 第 1 阶段
    result = await app.ainvoke(
        {"messages": [{
            "role": "user",
            "content": "帮我更新 'Python 入门' 笔记, 在原内容基础上加上 '核心数据结构: list/dict/tuple/set'"
        }]},
        config=config,
    )

    # 检查 interrupt
    if result.get("__interrupt__"):
        iv = result["__interrupt__"][0].value
        print(f"⏸️  [Edit Review interrupt]")
        print(f"   笔记: {iv['title']}")
        print(f"   Model 提议的新内容:")
        print(f"   ┌─────────────────────────────────")
        print(f"   │ {iv['proposed_content']}")
        print(f"   └─────────────────────────────────")
        print(f"   {iv['message']}\n")

        print(f"👤 [用户决定]: {user_decision[:60]}...\n" if len(user_decision) > 60 else f"👤 [用户决定]: {user_decision}\n")

        # Resume
        result = await app.ainvoke(Command(resume=user_decision), config=config)

    print(f"━" * 60)
    print(f"\n💬 Agent 最终回答:")
    print(result["messages"][-1].content)
    print(f"\n📚 当前 'Python 入门' 内容: {notes['Python 入门']}\n")


if __name__ == "__main__":
    asyncio.run(main())