"""路径 B + MCP: 工具来源换 stdio MCP server,其余与 agent_graph.py 一字不差。
C2 模块产物。单一变量纪律:agent_graph.py 的 Step 1-4 一字不动,只在最前面
加 Step 0(把 `from common import tools` 换成从 MCP server 异步拉取)。
"""

import asyncio
import sys
from pathlib import Path

from common import model   # 只 import model,不 import tools(tools 改走 MCP)
from langchain_mcp_adapters.client import MultiServerMCPClient
from langgraph.graph import StateGraph, START, END, MessagesState
from langgraph.prebuilt import ToolNode


# ===== Step 0: 从 MCP server 加载 tools(替代 `from common import tools`)=====
# 设计:模块 import 时一次性 asyncio.run() 拿到 tools,从此 app.invoke() 全程同步,
# runner 看不出和 agent_graph 的区别——这才是真正的"单一变量"。
SERVER_PATH = Path(__file__).parent / "notebook_mcp_server.py"

_client = MultiServerMCPClient({
    "notebook": {
        "command": sys.executable,          # 当前解释器,确保 venv 一致(同 smoke test)
        "args": [str(SERVER_PATH)],
        "transport": "stdio",
    }
})


async def _load_tools():
    return await _client.get_tools()


tools = asyncio.run(_load_tools())
# ↑ 从这一行往下,与 agent_graph.py 完全一致(只是 tools 的来源换了)。


# ===== Step 1: 给 model 绑定 tools =====
model_with_tools = model.bind_tools(tools)


# ===== Step 2: 定义 "llm 节点" 函数 =====
async def call_llm(state: MessagesState) -> dict:
    """LLM 节点:把当前 messages 送给 model,把 model 的回复作为状态更新返回。"""
    response = await model_with_tools.ainvoke(state["messages"])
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

graph.add_node("llm", call_llm)
graph.add_node("tools", ToolNode(tools))

graph.add_edge(START, "llm")
graph.add_conditional_edges("llm", should_continue, {
    "tools": "tools",
    END: END,
})
graph.add_edge("tools", "llm")

app = graph.compile()


async def main():
    question = sys.argv[1] if len(sys.argv) > 1 else "我有哪些笔记?"
    print(f"\n>>> 用户问: {question}\n")

    result = await app.ainvoke({"messages": [{"role": "user", "content": question}]})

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
    asyncio.run(main())
