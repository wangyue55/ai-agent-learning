"""Demo 2: reasoning token 监控 + 工具使用模式对比
对比 deepseek-chat (普通) vs deepseek-reasoner (推理模型) 的行为差异
"""

import sys
import time
import asyncio
from dotenv import load_dotenv
from common import tools  # 复用 5 个知识管理工具
from langchain_deepseek import ChatDeepSeek
from langchain_core.callbacks import BaseCallbackHandler
from langchain_core.runnables import RunnableConfig
from langgraph.graph import StateGraph, START, END, MessagesState
from langgraph.prebuilt import ToolNode

load_dotenv()


class ReasoningHandler(BaseCallbackHandler):
    """可观测性 callback —— 专注 reasoning token + 工具使用模式"""

    def __init__(self):
        self.llm_starts = {}
        self.tool_starts = {}
        self.llm_call_count = 0
        self.total_input = 0
        self.total_output = 0
        self.reasoning_tokens = 0
        self.tools_requested = []   # model 申请过的工具
        self.tools_executed = []    # 实际执行的工具

    def on_llm_start(self, serialized, prompts, *, run_id, **kwargs):
        self.llm_starts[run_id] = time.time()
        self.llm_call_count += 1

    def on_llm_end(self, response, *, run_id, **kwargs):
        duration = time.time() - self.llm_starts.pop(run_id, time.time())

        inp = out = reasoning = 0
        # 从 generations 里的 message 抓
        if response.generations:
            gen = response.generations[0][0]
            msg = getattr(gen, "message", None)
            if msg:
                um = getattr(msg, "usage_metadata", None) or {}
                inp = um.get("input_tokens", 0)
                out = um.get("output_tokens", 0)
                # reasoning token 在 output_token_details 里
                details = um.get("output_token_details", {}) or {}
                reasoning = details.get("reasoning", 0)
                # 记录 model 申请的工具
                for tc in getattr(msg, "tool_calls", None) or []:
                    self.tools_requested.append(tc["name"])
        # 兜底: 从 llm_output 原始 usage 抓 reasoning
        if not reasoning and response.llm_output:
            usage = response.llm_output.get("token_usage", {}) or {}
            cd = usage.get("completion_tokens_details", {}) or {}
            reasoning = cd.get("reasoning_tokens", 0)

        self.total_input += inp
        self.total_output += out
        self.reasoning_tokens += reasoning

        extra = f" | ⭐ reasoning={reasoning}" if reasoning else ""
        print(f"  🧠 [LLM] 耗时 {duration:.2f}s | in={inp} out={out}{extra}")

    def on_tool_start(self, serialized, input_str, *, run_id, **kwargs):
        name = serialized.get("name", "unknown")
        self.tool_starts[run_id] = name
        self.tools_executed.append(name)

    def print_summary(self, model_name):
        print("\n" + "=" * 60)
        print(f"📊 Reasoning 监控汇总 —— model: {model_name}")
        print("=" * 60)
        print(f"LLM 调用次数: {self.llm_call_count}")
        print(f"Token: input={self.total_input}, output={self.total_output}")
        print(f"⭐ reasoning token 总量: {self.reasoning_tokens}")
        print(f"model 申请的工具 ({len(self.tools_requested)}): {self.tools_requested}")
        print(f"实际执行的工具 ({len(self.tools_executed)}): {self.tools_executed}")
        print("=" * 60)


def build_app(model_name: str):
    """参数化构建 graph —— model 可切换"""
    model = ChatDeepSeek(model=model_name)
    model_with_tools = model.bind_tools(tools)

    async def call_llm(state: MessagesState, config: RunnableConfig) -> dict:
        response = await model_with_tools.ainvoke(state["messages"], config)
        return {"messages": [response]}

    def should_continue(state: MessagesState) -> str:
        if state["messages"][-1].tool_calls:
            return "tools"
        return END

    g = StateGraph(MessagesState)
    g.add_node("llm", call_llm)
    g.add_node("tools", ToolNode(tools))
    g.add_edge(START, "llm")
    g.add_conditional_edges("llm", should_continue, {"tools": "tools", END: END})
    g.add_edge("tools", "llm")
    return g.compile()


async def main():
    # 命令行选 model: deepseek-chat (普通) / deepseek-reasoner (推理)
    model_name = sys.argv[1] if len(sys.argv) > 1 else "deepseek-chat"

    app = build_app(model_name)
    handler = ReasoningHandler()

    question = "AI Agent 设计原则那篇笔记有多少字?"
    print(f">>> model: {model_name}")
    print(f">>> 用户问: {question}")
    print("━" * 60)

    result = await app.ainvoke(
        {"messages": [{"role": "user", "content": question}]},
        config={"callbacks": [handler]},
    )

    print("━" * 60)
    print(f"\n💬 最终回答:\n{result['messages'][-1].content}")
    handler.print_summary(model_name)


if __name__ == "__main__":
    asyncio.run(main())