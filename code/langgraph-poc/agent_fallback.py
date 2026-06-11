"""Part 2: reasoning model + fallback 综合 demo
LangGraph 没有 Pydantic AI 的 FallbackModel, 但 LangChain Runnable 自带 with_fallbacks()
"""

import sys
import asyncio
from dotenv import load_dotenv
from common import tools
from langchain_deepseek import ChatDeepSeek
from langchain_core.callbacks import BaseCallbackHandler
from langchain_core.runnables import RunnableConfig
from langgraph.graph import StateGraph, START, END, MessagesState
from langgraph.prebuilt import ToolNode

load_dotenv()


class FallbackMonitor(BaseCallbackHandler):
    """监控 fallback —— 记录 LLM 调用成功/失败"""

    def __init__(self):
        self.llm_attempts = 0
        self.llm_errors = 0
        self.llm_success = 0

    def on_llm_start(self, serialized, prompts, **kwargs):
        self.llm_attempts += 1

    def on_llm_error(self, error, **kwargs):
        self.llm_errors += 1
        print(f"  ⚠️ [LLM 调用失败] {type(error).__name__}: {str(error)[:80]}")
        print(f"  ↳ with_fallbacks 将自动切换到 fallback model")

    def on_llm_end(self, response, **kwargs):
        self.llm_success += 1
        model_name = "?"
        if response.llm_output:
            model_name = response.llm_output.get("model_name", "?")
        print(f"  ✅ [LLM 调用成功] model={model_name}")

    def print_summary(self):
        print("\n" + "=" * 60)
        print("📊 Fallback 监控汇总")
        print(f"  LLM 调用尝试: {self.llm_attempts}")
        print(f"  失败次数: {self.llm_errors}")
        print(f"  成功次数: {self.llm_success}")
        if self.llm_errors > 0:
            print(f"  ⚠️ 发生了 fallback —— primary 失败 {self.llm_errors} 次, fallback 接管")
        else:
            print(f"  ✅ 无 fallback —— primary model 全程正常")
        print("=" * 60)


def build_app(mode: str):
    """构建带 fallback 的 graph
    mode=healthy: primary=deepseek-reasoner (正常)
    mode=broken:  primary=坏 model 名 (触发 fallback)
    """
    if mode == "broken":
        # 故意用不存在的 model 名, 模拟 reasoning model 不可用
        primary = ChatDeepSeek(model="deepseek-nonexistent-model").bind_tools(tools)
        print(">>> primary model: deepseek-nonexistent-model (故意制造故障)")
    else:
        primary = ChatDeepSeek(model="deepseek-reasoner").bind_tools(tools)
        print(">>> primary model: deepseek-reasoner")

    # fallback 永远是稳定的 deepseek-chat
    fallback = ChatDeepSeek(model="deepseek-chat").bind_tools(tools)
    print(">>> fallback model: deepseek-chat")

    # ⭐ LangChain 原生 with_fallbacks —— primary 失败自动切 fallback
    model_with_fallback = primary.with_fallbacks([fallback])

    async def call_llm(state: MessagesState, config: RunnableConfig) -> dict:
        response = await model_with_fallback.ainvoke(state["messages"], config)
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
    mode = sys.argv[1] if len(sys.argv) > 1 else "healthy"
    app = build_app(mode)
    monitor = FallbackMonitor()

    question = "我有哪些笔记?"
    print(f">>> 用户问: {question}")
    print("━" * 60)

    result = await app.ainvoke(
        {"messages": [{"role": "user", "content": question}]},
        config={"callbacks": [monitor]},
    )

    print("━" * 60)
    print(f"\n💬 最终回答:\n{result['messages'][-1].content}")
    monitor.print_summary()


if __name__ == "__main__":
    asyncio.run(main())