from mcp.server.fastmcp import FastMCP
from notebook_logic import (
    _get_current_time, _list_notes, _read_note, _search_notes, _count_words
)

mcp = FastMCP("notebook")

@mcp.tool()
def get_current_time() -> str:
    """获取当前时间,返回 ISO 8601 格式字符串。"""
    return _get_current_time()

@mcp.tool()
def list_notes() -> str:
    """列出所有笔记的标题。当用户想知道有哪些笔记、看目录时使用。"""
    return _list_notes()

@mcp.tool()
def read_note(title: str) -> str:
    """读取指定标题的笔记内容。当用户想看某篇笔记具体内容时使用。

    Args:
        title: 笔记标题
    """
    return _read_note(title)

@mcp.tool()
def search_notes(keyword: str) -> str:
    """搜索包含关键词的笔记。当用户想找某个 topic 的笔记时使用。

    Args:
        keyword: 搜索关键词
    """
    return _search_notes(keyword)

@mcp.tool()
def count_words(text: str) -> str:
    """统计文本字数。当用户问'这个/那段内容的字数'时使用。

    Args:
        text: 要统计字数的文本
    """
    return _count_words(text)

if __name__ == "__main__":
    mcp.run()