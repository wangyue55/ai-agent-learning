"""Demo 3: 断点续跑 (fault-tolerant)
验证: 工具失败 → 重启后从失败点继续, 不重跑已成功的工具
"""

import asyncio
import os
from common import model
from langchain_core.runnables import RunnableConfig
from langchain_core.tools import tool
from langgraph.graph import StateGraph, START, END, MessagesState
from langgraph.prebuilt import ToolNode
from langgraph.checkpoint.sqlite.aio import AsyncSqliteSaver

# ⭐ 一个会"按需失败"的工具(用环境变量控制)
@tool
def get_user_profile(user_id: str) -> str:
    """获取用户档案。"""
    if os.environ.get("FAIL_PROFILE") == "1":
        raise RuntimeError("数据库连接超时(模拟故障)")
    return f"用户 {user_id}: 王玥, 喜欢 Python, 学 LangGraph"


@tool
def get_user_preferences(user_id: str) -> str:
    """获取用户偏好设置。"""
    return f"用户 {user_id} 偏好: 深色模式, 中文界面, 推送通知关闭"


tools = [get_user_profile, get_user_preferences]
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


async def main():
    async with AsyncSqliteSaver.from_conn_string("checkpoints_recovery.db") as checkpointer:
        app = graph_builder.compile(checkpointer=checkpointer)
        thread_id = "demo-3-recovery"
        config = {"configurable": {"thread_id": thread_id}}

        # ⭐ 关键: 先看有没有未完成的 checkpoint
        snapshot = await app.aget_state(config)
        is_resuming = bool(snapshot.values and snapshot.next)

        if is_resuming:
            print(f"\n📌 检测到未完成的执行 (下一步: {snapshot.next})")
            print(f"   从 checkpoint 继续,不传新输入\n")
            input_data = None   # ⭐ None = resume
        else:
            print("\n🆕 全新对话\n")
            input_data = {"messages": [{
                "role": "user",
                "content": "查一下用户 wangyue 的档案和偏好设置"
            }]}

        try:
            result = await app.ainvoke(input_data, config=config)
            print(f"\n✅ 成功完成")
            print(f"Agent: {result['messages'][-1].content}\n")
        except Exception as e:
            print(f"\n❌ 失败: {e}\n")
            print("--- checkpoint 历史 ---")
            async for snapshot in app.aget_state_history(config):
                msgs = snapshot.values.get("messages", [])
                print(f"\n  checkpoint, next={snapshot.next}, msgs={len(msgs)}")
                for m in msgs:
                    cls = m.__class__.__name__
                    if hasattr(m, 'tool_calls') and m.tool_calls:
                        print(f"    [{cls}] tool_calls={[tc['name'] for tc in m.tool_calls]}")
                    else:
                        content = m.content[:60] if isinstance(m.content, str) else str(m.content)[:60]
                        print(f"    [{cls}] {content}")

if __name__ == "__main__":
    asyncio.run(main())