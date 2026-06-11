"""共享代码:notes、tools、model。被两条路径都引用。

C2 重构:notes 和 5 段底层逻辑搬到 notebook_logic.py(单一来源),
本文件的 @tool 包装只 delegate。公开接口(notes / 各工具 / tools / model)未变,
现有 agent 脚本零影响。"""

import os
from dotenv import load_dotenv
from langchain_core.tools import tool
from langchain_deepseek import ChatDeepSeek

# 从单一来源 import(同时 re-export notes,保持 `from common import notes` 可用)
from notebook_logic import (
    notes,
    _get_current_time,
    _list_notes,
    _read_note,
    _search_notes,
    _count_words,
)

load_dotenv()


# ===== 5 个工具 =====
# 关键新写法:用 @tool 装饰器,docstring 自动成为 description (model 看的)
# 对比 Session 2 的 TS schema 写法,这是天差地别的简洁
# C2 后:函数体只 delegate 到 notebook_logic,docstring 一字不改(描述就是接口)

@tool
def get_current_time() -> str:
    """获取当前时间,返回 ISO 8601 格式字符串。"""
    return _get_current_time()


@tool
def list_notes() -> str:
    """列出所有笔记的标题。当用户想知道有哪些笔记、看目录时使用。"""
    return _list_notes()


@tool
def read_note(title: str) -> str:
    """读取指定标题的笔记内容。当用户想看某篇笔记具体内容时使用。

    Args:
        title: 笔记标题
    """
    return _read_note(title)


@tool
def search_notes(keyword: str) -> str:
    """搜索包含关键词的笔记。当用户想找某个 topic 的笔记时使用。

    Args:
        keyword: 搜索关键词
    """
    return _search_notes(keyword)


@tool
def count_words(text: str) -> str:
    """统计文本字数。当用户问'这个/那段内容的字数'时使用。

    Args:
        text: 要统计字数的文本
    """
    return _count_words(text)


tools = [get_current_time, list_notes, read_note, search_notes, count_words]

# ===== 模型 =====
model = ChatDeepSeek(
    model="deepseek-chat",
    streaming=True,   # ← 显式开
)
