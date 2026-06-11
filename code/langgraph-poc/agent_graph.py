"""路径 B: 用 StateGraph 手动构图,看清 create_agent 背后的真相。"""

import sys
from common import model, tools
from langgraph.graph import StateGraph, START, END, MessagesState
from langgraph.prebuilt import ToolNode


# ===== Step 1: 给 model 绑定 tools =====
# model 默认不知道有哪些 tools 可用,要显式 bind
# (create_agent 内部也是这么做的,只是帮你 bind 了)
model_with_tools = model.bind_tools(tools)


# ===== Step 2: 定义 "llm 节点" 函数 =====
# 节点 = 接受 State,返回 State 的"局部更新"
def call_llm(state: MessagesState) -> dict:
    """LLM 节点:把当前 messages 送给 model,把 model 的回复作为状态更新返回。"""
    response = model_with_tools.invoke(state["messages"])
    # MessagesState 内置 add_messages reducer,所以 [response] 会自动 append 到 messages
    # 这就解决了 Session 2 你手写的 `messages.push(assistantMessage)`
    return {"messages": [response]}


# ===== Step 3: 定义路由函数(条件边的判断逻辑) =====
def should_continue(state: MessagesState) -> str:
    """根据最后一条消息判断:有 tool_calls 走 tools,没有就 END。"""
    last_message = state["messages"][-1]
    if last_message.tool_calls:
        return "tools"
    return END


# ===== Step 4: 构图 =====
graph = StateGraph(MessagesState)

# 加节点
graph.add_node("llm", call_llm)
graph.add_node("tools", ToolNode(tools))  # ToolNode 内置工具执行节点,接管"解析 args + 执行 + 封装 ToolMessage"

# 加边 —— 这是 LangGraph 思维的核心
graph.add_edge(START, "llm")                          # 入口 → llm
graph.add_conditional_edges("llm", should_continue, { # llm 之后的条件边
    "tools": "tools",                                  # 有 tool_calls → tools
    END: END,                                          # 无 tool_calls → 结束
})
graph.add_edge("tools", "llm")                        # ⭐ tools → llm,这一行就是"循环"!

app = graph.compile()


def main():
    question = sys.argv[1] if len(sys.argv) > 1 else "我有哪些笔记?"
    print(f"\n>>> 用户问: {question}\n")

    result = app.invoke({"messages": [{"role": "user", "content": question}]})

    print("=" * 60)
    print("完整 messages 轨迹:")
    print("=" * 60)
    for i, msg in enumerate(result["messages"]):
        print(f"\n--- [{i}] {msg.__class__.__name__} ---")
        if hasattr(msg, 'content') and msg.content:
            print(f"content: {msg.content}")
        if hasattr(msg, 'tool_calls') and msg.tool_calls:
            print(f"tool_calls: {msg.tool_calls}")


if __name__ == "__main__":
    main()