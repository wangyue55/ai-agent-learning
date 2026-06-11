"""路径 A: 用 create_agent 一行出 Agent。"""
import sys
from common import model, tools

# v1.0 推荐:新 API 来自 langchain.agents
# 如果 import 失败 (老版本),改成下面这行兜底:
from langgraph.prebuilt import create_react_agent as create_agent
# from langchain.agents import create_agent

# ===== 核心:就这一行 =====
agent = create_agent(model, tools)


def main():
    question = sys.argv[1] if len(sys.argv) > 1 else "我有哪些笔记?"
    print(f"\n>>> 用户问: {question}\n")

    result = agent.invoke({"messages": [{"role": "user", "content": question}]})

    # 打印整个对话轨迹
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