"""路径 B: 高级流式 - stream_mode 多模式组合(节点进度 + token 级流式)

注意: 之前用 astream_events(version="v2") 不工作,原因是
LangGraph 1.x + Python 3.9 + ChatDeepSeek 的 chat-model 事件没正确 propagate。
这里改用 stream_mode=["updates", "messages"] 多模式组合,这是 LangGraph 官方
推荐的"production streaming"方式。
"""

import sys
import asyncio
from common import model, tools
from langchain_core.messages import AIMessageChunk
from langchain_core.runnables import RunnableConfig
from langgraph.graph import StateGraph, START, END, MessagesState
from langgraph.prebuilt import ToolNode

model_with_tools = model.bind_tools(tools)


async def call_llm(state: MessagesState, config: RunnableConfig) -> dict:
    """LLM 节点。传入 config 让 LangGraph 的流式 callbacks 能注入到模型调用中。"""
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
app = graph.compile()


async def main():
    question = sys.argv[1] if len(sys.argv) > 1 else "AI Agent 设计原则那篇笔记有多少字?"
    print(f"\n>>> 用户问: {question}\n")
    print("━" * 60)

    is_streaming = False  # 当前是否在 token 流模式

    # ⭐ 关键: stream_mode 是个列表,同时拉两种事件
    #   - "messages": 每个 token 一个事件 (打字机的源头)
    #   - "updates": 每个节点完成一个事件 (工具的源头)
    async for mode, chunk in app.astream(
        {"messages": [{"role": "user", "content": question}]},
        stream_mode=["updates", "messages"],
    ):
        # ===== Token 级流式 =====
        if mode == "messages":
            # chunk 是 (message_chunk, metadata) 元组
            msg_chunk, _metadata = chunk
            if isinstance(msg_chunk, AIMessageChunk) and msg_chunk.content:
                if not is_streaming:
                    print(f"\n💬 [model 流式]: ", end="", flush=True)
                    is_streaming = True
                # ⭐ 一个 token 一个 token 打印
                print(msg_chunk.content, end="", flush=True)

        # ===== 节点完成事件 =====
        elif mode == "updates":
            # chunk 形如 {"node_name": {state_update}}
            for node_name, node_output in chunk.items():
                # 如果在流式输出,先换行收尾
                if is_streaming:
                    print()
                    is_streaming = False

                if node_name == "llm":
                    # llm 节点完成: 如果决定调工具,显示申请
                    last_msg = node_output["messages"][-1]
                    if hasattr(last_msg, "tool_calls") and last_msg.tool_calls:
                        for tc in last_msg.tool_calls:
                            print(f"\n🔧 [工具申请] {tc['name']}({tc['args']})")

                elif node_name == "tools":
                    # tools 节点完成: 显示每个工具的结果
                    for msg in node_output["messages"]:
                        if hasattr(msg, "name") and hasattr(msg, "content"):
                            content_preview = str(msg.content)[:100]
                            print(f"✅ [工具完成] {msg.name} → {content_preview}")

    print("\n" + "━" * 60)
    print("✨ 完成")


if __name__ == "__main__":
    asyncio.run(main())