"""Demo 1: 基础会话记忆 - MemorySaver
验证: 同一 thread_id 下,agent 跨多次 invoke 共享 state
"""

import asyncio
from common import model, tools
from langchain_core.runnables import RunnableConfig
from langgraph.graph import StateGraph, START, END, MessagesState
from langgraph.prebuilt import ToolNode
from langgraph.checkpoint.memory import MemorySaver  # ⭐ 新增

model_with_tools = model.bind_tools(tools)


async def call_llm(state: MessagesState, config: RunnableConfig) -> dict:
    response = await model_with_tools.ainvoke(state["messages"], config)
    return {"messages": [response]}


def should_continue(state: MessagesState) -> str:
    if state["messages"][-1].tool_calls:
        return "tools"
    return END


graph = StateGraph(MessagesState)
graph.add_node("llm", call_llm)
graph.add_node("tools", ToolNode(tools))
graph.add_edge(START, "llm")
graph.add_conditional_edges("llm", should_continue, {"tools": "tools", END: END})
graph.add_edge("tools", "llm")

# ⭐ 关键 1: 编译时传 checkpointer
checkpointer = MemorySaver()
app = graph.compile(checkpointer=checkpointer)


async def chat(question: str, thread_id: str) -> str:
    """单轮对话。同 thread_id 共享 state。"""
    # ⭐ 关键 2: config 里指定 thread_id
    config = {"configurable": {"thread_id": thread_id}}
    result = await app.ainvoke(
        {"messages": [{"role": "user", "content": question}]},
        config=config,
    )
    return result["messages"][-1].content


async def main():
    thread_id = "demo-1-conversation"

    print("━" * 60)
    print("第 1 轮:")
    answer = await chat("我叫王玥,在学 LangGraph", thread_id)
    print(f"Agent: {answer}\n")

    print("第 2 轮:")
    answer = await chat("我叫什么名字?", thread_id)
    print(f"Agent: {answer}\n")

    print("第 3 轮(新 thread_id):")
    answer = await chat("我叫什么名字?", "different-thread")
    print(f"Agent: {answer}\n")

    # ⭐ 关键 3: 查看 state(checkpointer 让 state 可观测)
    print("━" * 60)
    print("第 1 个 thread 的当前 state(最新 checkpoint):")
    config = {"configurable": {"thread_id": thread_id}}
    snapshot = await app.aget_state(config)
    for msg in snapshot.values["messages"]:
        print(f"  [{msg.__class__.__name__}] {msg.content[:60]}")


if __name__ == "__main__":
    asyncio.run(main())