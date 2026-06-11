"""MCP server 协议层 smoke-test(validate-first)。

跑法: uv run python smoke_test_mcp_server.py
退出码: 0 全过 / 1 任一断言失败 / 2 找不到 server 文件

设计:用官方 mcp SDK 直连 stdio,不走 langchain-mcp-adapters——
   把"server 协议层稳不稳"和"adapter/agent 接得对不对"隔成两层。
   这一关过了 agent 还 fail,问题只可能在 adapter 那侧,定位面减半。

覆盖:连接 / 工具发现 / 描述漂移哨兵 / happy path / error path / 端到端基准任务复现。
"""

import asyncio
import json
import sys
from datetime import datetime
from pathlib import Path

from mcp import ClientSession, StdioServerParameters
from mcp.client.stdio import stdio_client

SERVER_PATH = Path(__file__).parent / "notebook_mcp_server.py"

EXPECTED_TOOLS = {
    "get_current_time",
    "list_notes",
    "read_note",
    "search_notes",
    "count_words",
}

EXPECTED_TITLES = {
    "Python 入门",
    "TypeScript 基础",
    "React 状态管理",
    "Git 工作流",
    "AI Agent 设计原则",
}

AI_AGENT_NOTE = "核心框架由 Planning、Memory、Tool Use 组成。ReAct 模式。RAG 检索增强。Function Calling。"


# ---------- 小工具 ----------
results = {"pass": 0, "fail": 0}


def check(name: str, ok: bool, detail: str = ""):
    tag = "PASS" if ok else "FAIL"
    suffix = f"  ← {detail}" if detail else ""
    print(f"  [{tag}] {name}{suffix}")
    results["pass" if ok else "fail"] += 1


def text_of(call_result) -> str:
    """从 call_tool 返回里取字符串(TextContent.text)。"""
    return call_result.content[0].text


def section(title: str):
    print(f"\n== {title} ==")


# ---------- 主流程 ----------
async def main():
    if not SERVER_PATH.exists():
        print(f"FATAL: 找不到 server 文件: {SERVER_PATH}")
        sys.exit(2)

    params = StdioServerParameters(
        command=sys.executable,             # 当前解释器,确保 venv/依赖一致(躲掉踩坑 2)
        args=[str(SERVER_PATH)],
    )
    print(f"启动 server: {sys.executable} {SERVER_PATH}")

    async with stdio_client(params) as (read, write):
        async with ClientSession(read, write) as session:
            await session.initialize()

            section("连接 + 工具发现")
            check("01 connect + initialize", True)

            list_result = await session.list_tools()
            tool_names = {t.name for t in list_result.tools}
            missing = EXPECTED_TOOLS - tool_names
            extra = tool_names - EXPECTED_TOOLS
            check(
                "02 列出 5 个工具,名字完全匹配(无前缀污染)",
                not missing and not extra,
                f"missing={missing} extra={extra}" if (missing or extra) else "",
            )

            section("描述漂移哨兵(description = model 看到的接口)")
            desc = {t.name: (t.description or "") for t in list_result.tools}
            checks = [
                ("03 get_current_time 描述", "get_current_time", "获取当前时间"),
                ("04 list_notes 描述",       "list_notes",       "列出所有笔记的标题"),
                ("05 read_note 描述",        "read_note",        "读取指定标题的笔记内容"),
                ("06 search_notes 描述",     "search_notes",     "搜索包含关键词的笔记"),
                ("07 count_words 描述",      "count_words",      "统计文本字数"),
            ]
            for label, name, expected_prefix in checks:
                got = desc.get(name, "")
                check(label, got.startswith(expected_prefix), got[:40])

            section("Happy path")
            r = await session.call_tool("get_current_time", {})
            ts = text_of(r)
            try:
                datetime.fromisoformat(ts)
                check("08 get_current_time() 返回合法 ISO 8601", True, ts)
            except ValueError:
                check("08 get_current_time() 返回合法 ISO 8601", False, ts)

            r = await session.call_tool("list_notes", {})
            titles = set(json.loads(text_of(r)))
            check(
                "09 list_notes() 返回 5 个已知标题",
                titles == EXPECTED_TITLES,
                f"got={sorted(titles)}",
            )

            r = await session.call_tool("read_note", {"title": "AI Agent 设计原则"})
            content = text_of(r)
            check(
                "10 read_note(AI Agent 设计原则) 内容字符级一致",
                content == AI_AGENT_NOTE,
                f"len={len(content)}",
            )

            r = await session.call_tool("search_notes", {"keyword": "Python"})
            hits = json.loads(text_of(r))
            check(
                "11 search_notes(Python) 命中 Python 入门",
                "Python 入门" in hits,
                f"hits={hits}",
            )

            r = await session.call_tool("count_words", {"text": "abc"})
            check("12 count_words('abc') == '3'", text_of(r) == "3", text_of(r))

            section("Error path(good/bad fixture)")
            r = await session.call_tool("read_note", {"title": "不存在的笔记"})
            check(
                "13 read_note(不存在) 走 Error 分支",
                text_of(r).startswith("Error:"),
                text_of(r)[:50],
            )

            r = await session.call_tool("search_notes", {"keyword": "xyzzy_nope"})
            check(
                "14 search_notes(无命中) 走 Error 分支",
                text_of(r).startswith("Error:"),
                text_of(r)[:50],
            )

            r = await session.call_tool("count_words", {"text": ""})
            check(
                "15 count_words('') 走 Error 分支",
                text_of(r).startswith("Error:"),
                text_of(r)[:50],
            )

            section("端到端:基准任务的服务端复现")
            r = await session.call_tool("read_note", {"title": "AI Agent 设计原则"})
            note = text_of(r)
            r = await session.call_tool("count_words", {"text": note})
            check(
                "16 read_note → count_words == '69'(基准任务在 server 层应已成立)",
                text_of(r) == "69",
                f"got={text_of(r)}",
            )

    print(f"\n{'=' * 48}")
    print(f"PASS {results['pass']}  FAIL {results['fail']}")
    if results["fail"]:
        sys.exit(1)


if __name__ == "__main__":
    asyncio.run(main())
