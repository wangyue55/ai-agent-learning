"""纯笔记逻辑:notes + 5 段底层实现。
零重型依赖(不碰 langchain / model / dotenv),被 common.py(@tool 路径)
和 notebook_mcp_server.py(MCP 路径)共同 import,作为单一来源。"""

import json
from datetime import datetime

# Mock notes (与 Session 2 完全一致)
notes = {
    'Python 入门': 'Python 是一门动态类型的解释型语言,语法简洁。核心数据结构有 list、dict、tuple、set。',
    'TypeScript 基础': 'TypeScript 在 JS 基础上引入了静态类型系统。核心特性 interface、Type Alias、Generics。strict 模式能避免运行时 undefined 错误。',
    'React 状态管理': '局部状态推荐 useState 或 useReducer;跨组件用 Context API 或 Zustand/Redux。单向数据流。',
    'Git 工作流': 'Feature Branch 模式。PR/Code Review。merge vs rebase。squash 合并琐碎记录。',
    'AI Agent 设计原则': '核心框架由 Planning、Memory、Tool Use 组成。ReAct 模式。RAG 检索增强。Function Calling。',
}


# ===== 5 段底层逻辑(从原 common.py 的 @tool 函数体原样搬来,逻辑未改) =====

def _get_current_time() -> str:
    return datetime.now().isoformat()


def _list_notes() -> str:
    return json.dumps(list(notes.keys()), ensure_ascii=False)


def _read_note(title: str) -> str:
    if title not in notes:
        available = ", ".join(notes.keys())
        return f'Error: 笔记 "{title}" 不存在。可用笔记: {available}'
    return notes[title]


def _search_notes(keyword: str) -> str:
    keyword_lower = keyword.lower()
    matches = [
        title for title, content in notes.items()
        if keyword_lower in title.lower() or keyword_lower in content.lower()
    ]
    if not matches:
        available = ", ".join(notes.keys())
        return f'Error: 未找到包含关键词 "{keyword}" 的笔记。可用笔记: {available}'
    return json.dumps(matches, ensure_ascii=False)


def _count_words(text: str) -> str:
    if not text:
        return 'Error: text 为空'
    return str(len(text))
