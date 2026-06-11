"""独立测试 ChatDeepSeek 的 streaming - 不经过 LangGraph"""
import asyncio
from common import model

async def test():
    print("开始流式输出:")
    async for chunk in model.astream("用中文写一个关于程序员的50字笑话"):
        if chunk.content:
            print(chunk.content, end="", flush=True)
    print("\n完成")

asyncio.run(test())