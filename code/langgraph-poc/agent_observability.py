"""Demo 1+3: 自建 callback + Langfuse 并存
自己的 callback 做本地汇总, Langfuse callback 把 trace 送到云端 dashboard
"""

import time
import asyncio
from dotenv import load_dotenv
from common import model, tools
from langchain_core.callbacks import BaseCallbackHandler
from langchain_core.runnables import RunnableConfig
from langgraph.graph import StateGraph, START, END, MessagesState
from langgraph.prebuilt import ToolNode
from langfuse.langchain import CallbackHandler as LangfuseHandler
from langfuse import get_client

load_dotenv()


# ============================================================
# Demo 1: 自己写的 observability callback
# ============================================================
class ObservabilityHandler(BaseCallbackHandler):
    """自建可观测性 callback —— 采集耗时 / token / 错误"""

    def __init__(self):
        self.llm_starts = {}       # run_id -> start_time
        self.tool_starts = {}      # run_id -> (name, start_time)
        self.total_tokens = {"input": 0, "output": 0, "total": 0}
        self.tool_timings = []     # [(name, duration), ...]
        self.llm_call_count = 0
        self.errors = []

    # ===== LLM 事件 =====
    def on_llm_start(self, serialized, prompts, *, run_id, **kwargs):
        self.llm_starts[run_id] = time.time()
        self.llm_call_count += 1

    def on_llm_end(self, response, *, run_id, **kwargs):
        duration = time.time() - self.llm_starts.pop(run_id, time.time())

        # 提取 token usage (兼容多种位置)
        usage = {}
        if response.llm_output:
            usage = (response.llm_output.get("token_usage")
                     or response.llm_output.get("usage") or {})
        if not usage and response.generations:
            gen = response.generations[0][0]
            if hasattr(gen, "message") and getattr(gen.message, "usage_metadata", None):
                um = gen.message.usage_metadata
                usage = {
                    "prompt_tokens": um.get("input_tokens", 0),
                    "completion_tokens": um.get("output_tokens", 0),
                    "total_tokens": um.get("total_tokens", 0),
                }

        inp = usage.get("prompt_tokens", 0)
        out = usage.get("completion_tokens", 0)
        self.total_tokens["input"] += inp
        self.total_tokens["output"] += out
        self.total_tokens["total"] += usage.get("total_tokens", inp + out)
        print(f"  🧠 [LLM] 耗时 {duration:.2f}s | tokens: in={inp} out={out}")

    # ===== 工具事件 =====
    def on_tool_start(self, serialized, input_str, *, run_id, **kwargs):
        name = serialized.get("name", "unknown")
        self.tool_starts[run_id] = (name, time.time())

    def on_tool_end(self, output, *, run_id, **kwargs):
        name, start = self.tool_starts.pop(run_id, ("unknown", time.time()))
        duration = time.time() - start
        self.tool_timings.append((name, duration))
        print(f"  🔧 [Tool] {name} 耗时 {duration:.3f}s")

    def on_tool_error(self, error, *, run_id, **kwargs):
        name, _ = self.tool_starts.pop(run_id, ("unknown", time.time()))
        self.errors.append((name, str(error)))
        print(f"  ❌ [Tool Error] {name}: {error}")

    # ===== 汇总 =====
    def print_summary(self):
        print("\n" + "=" * 60)
        print("📊 本地可观测性汇总 (自建 callback)")
        print("=" * 60)
        print(f"LLM 调用次数: {self.llm_call_count}")
        print(f"Token 总用量: input={self.total_tokens['input']}, "
              f"output={self.total_tokens['output']}, total={self.total_tokens['total']}")
        print(f"工具调用 {len(self.tool_timings)} 次:")
        for name, dur in self.tool_timings:
            print(f"  - {name}: {dur:.3f}s")
        if self.errors:
            print(f"⚠️  错误 {len(self.errors)} 个:")
            for name, err in self.errors:
                print(f"  - {name}: {err}")
        else:
            print("无错误")
        print("=" * 60)


# ============================================================
# Graph 定义 (复用 Session 7-8 的结构)
# ============================================================
model_with_tools = model.bind_tools(tools)


async def call_llm(state: MessagesState, config: RunnableConfig) -> dict:
    # ⭐ 必须传 config —— callback 通过 config 传播 (Session 7 的认知)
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
app = graph_builder.compile()


async def main():
    obs_handler = ObservabilityHandler()
    callbacks = [obs_handler]   # ⭐ 自建 callback —— 一定挂载

    # ⭐ Langfuse 可选化: observability 工具不该阻塞主程序
    #    tracing SaaS 连不上时, agent 本身要照常工作
    langfuse = None
    try:
        from langfuse import get_client
        from langfuse.langchain import CallbackHandler as LangfuseHandler
        _lf = get_client()
        if _lf.auth_check():
            callbacks.append(LangfuseHandler())
            langfuse = _lf
            print("✅ Langfuse 已连接\n")
        else:
            print("⚠️  Langfuse 认证失败 —— 跳过, 仅用本地 callback\n")
    except Exception as e:
        print(f"⚠️  Langfuse 不可用 ({type(e).__name__}) —— 跳过, 仅用本地 callback\n")

    question = "AI Agent 设计原则那篇笔记有多少字?"
    print(f">>> 用户问: {question}")
    print("━" * 60)

    result = await app.ainvoke(
        {"messages": [{"role": "user", "content": question}]},
        config={"callbacks": callbacks},
    )

    print("━" * 60)
    print(f"\n💬 最终回答:\n{result['messages'][-1].content}")
    obs_handler.print_summary()

    if langfuse:
        try:
            langfuse.flush()
            print("\n🔗 Langfuse trace 已上传")
        except Exception as e:
            print(f"\n⚠️  Langfuse flush 失败: {type(e).__name__}")


if __name__ == "__main__":
    asyncio.run(main())
