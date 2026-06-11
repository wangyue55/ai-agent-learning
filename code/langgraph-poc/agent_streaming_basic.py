"""路径 A: 基础流式 - stream_mode="updates" 观察节点进度"""

import sys
import asyncio
from common import model, tools
from langgraph.graph import StateGraph, START, END, MessagesState
from langgraph.prebuilt import ToolNode

# 复用 Session 3 的 graph 结构
model_with_tools = model.bind_tools(tools)

async def call_llm(state: MessagesState) -> dict:
    response = await model_with_tools.ainvoke(state["messages"])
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
    question = sys.argv[1] if len(sys.argv) > 1 else "我有哪些笔记?"
    print(f"\n>>> 用户问: {question}\n")
    print("━" * 60)

    # ⭐ 关键:用 astream 替代 invoke,stream_mode="updates" 拿节点进度
    async for chunk in app.astream(
        {"messages": [{"role": "user", "content": question}]},
        stream_mode="updates",
    ):
        # chunk 形如 {"node_name": {state_update}}
        for node_name, node_output in chunk.items():
            print(f"\n━━━ 节点 '{node_name}' 完成 ━━━")
            last_msg = node_output["messages"][-1]

            if hasattr(last_msg, "tool_calls") and last_msg.tool_calls:
                # llm 节点决定调工具
                for tc in last_msg.tool_calls:
                    print(f"  🔧 申请调用工具: {tc['name']}({tc['args']})")
            elif last_msg.__class__.__name__ == "ToolMessage":
                # tools 节点的输出
                print(f"  📊 工具返回: {str(last_msg.content)[:100]}")
            else:
                # llm 节点的最终回答
                print(f"  💬 最终回答: {last_msg.content}")


if __name__ == "__main__":
    asyncio.run(main())