"""Demo 2: 跨进程持久化 + Time-travel - SqliteSaver
验证:
  1. 关闭程序、重启,thread state 仍可恢复
  2. 列出所有历史 checkpoint
  3. 从某个历史 checkpoint 重启执行
"""

import sys
import asyncio
import sqlite3
from common import model, tools
from langchain_core.runnables import RunnableConfig
from langgraph.graph import StateGraph, START, END, MessagesState
from langgraph.prebuilt import ToolNode
from langgraph.checkpoint.sqlite.aio import AsyncSqliteSaver  # ⭐ async 版

model_with_tools = model.bind_tools(tools)


async def call_llm(state: MessagesState, config: RunnableConfig) -> dict:
    response = await model_with_tools.ainvoke(state["messages"], config)
    return {"messages": [response]}


def should_continue(state: MessagesState) -> str:
    if state["messages"][-1].tool_calls:
        return "tools"
    return END


# graph 定义(还没 compile,因为 checkpointer 要在 async context 里)
graph_builder = StateGraph(MessagesState)
graph_builder.add_node("llm", call_llm)
graph_builder.add_node("tools", ToolNode(tools))
graph_builder.add_edge(START, "llm")
graph_builder.add_conditional_edges("llm", should_continue, {"tools": "tools", END: END})
graph_builder.add_edge("tools", "llm")


async def run_chat(action: str):
    """根据命令行参数执行不同动作。

    action="say":  说一句话
    action="recall": 回忆名字
    action="history": 列出所有历史 checkpoint
    action="replay": 从某个历史 checkpoint 重启 (time-travel)
    """
    # ⭐ 关键 1: AsyncSqliteSaver 用 async with 上下文管理
    async with AsyncSqliteSaver.from_conn_string("checkpoints.db") as checkpointer:
        app = graph_builder.compile(checkpointer=checkpointer)
        thread_id = "demo-2-persistent"
        config = {"configurable": {"thread_id": thread_id}}

        if action == "say":
            answer = await _invoke(app, "我叫王玥,现在是 2026 年 5 月", config)
            print(f"Agent: {answer}\n")

        elif action == "recall":
            answer = await _invoke(app, "我叫什么? 现在是什么时间?", config)
            print(f"Agent: {answer}\n")

        elif action == "history":
            # ⭐ 关键 2: 列出所有历史 checkpoint
            print(f"\n━━━ Thread '{thread_id}' 的所有 checkpoint ━━━\n")
            count = 0
            async for snapshot in app.aget_state_history(config):
                count += 1
                last_msg = snapshot.values["messages"][-1] if snapshot.values.get("messages") else None
                last_content = last_msg.content[:40] if last_msg else "(空)"
                next_nodes = snapshot.next if snapshot.next else ("END",)
                print(f"[{count}] 下一步: {next_nodes}")
                print(f"    最后 message: {last_content}")
                print(f"    checkpoint_id: {snapshot.config['configurable'].get('checkpoint_id', '?')[:36]}")
                print()
            print(f"共 {count} 个 checkpoints\n")

        elif action == "replay":
            # ⭐ 关键 3: time-travel — 从某历史 checkpoint 重启
            # 取倒数第 3 个 checkpoint 作为重启点 (示例)
            snapshots = []
            async for s in app.aget_state_history(config):
                snapshots.append(s)
            if len(snapshots) < 3:
                print("checkpoint 太少,先跑几次 'say' 和 'recall'")
                return
            target = snapshots[2]  # 倒数第 3 个
            print(f"从 checkpoint {target.config['configurable']['checkpoint_id'][:36]} 重启")
            print(f"  那一刻的最后 message: {target.values['messages'][-1].content[:60]}")
            print(f"  下一步是: {target.next}\n")

            # 用 target.config 作为新调用的起点,加新输入
            answer = await _invoke(app, "继续之前的对话: 总结一下我们都聊了什么", target.config)
            print(f"Agent: {answer}\n")


async def _invoke(app, user_text, config):
    result = await app.ainvoke(
        {"messages": [{"role": "user", "content": user_text}]},
        config=config,
    )
    return result["messages"][-1].content


if __name__ == "__main__":
    action = sys.argv[1] if len(sys.argv) > 1 else "say"
    asyncio.run(run_chat(action))