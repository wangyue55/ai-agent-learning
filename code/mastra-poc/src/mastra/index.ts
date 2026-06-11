import { Mastra } from '@mastra/core';
import { Agent } from '@mastra/core/agent';
import { createTool } from '@mastra/core/tools';
import { z } from 'zod';
import { LibSQLStore } from '@mastra/libsql';


// ===== Mock notes (与之前完全一致) =====
const notes: Record<string, string> = {
    'Python 入门': 'Python 是一门动态类型的解释型语言,语法简洁。核心数据结构有 list、dict、tuple、set。',
    'TypeScript 基础': 'TypeScript 在 JS 基础上引入了静态类型系统。核心特性 interface、Type Alias、Generics。strict 模式能避免运行时 undefined 错误。',
    'React 状态管理': '局部状态推荐 useState 或 useReducer;跨组件用 Context API 或 Zustand/Redux。单向数据流。',
    'Git 工作流': 'Feature Branch 模式。PR/Code Review。merge vs rebase。squash 合并琐碎记录。',
    'AI Agent 设计原则': '核心框架由 Planning、Memory、Tool Use 组成。ReAct 模式。RAG 检索增强。Function Calling。',
};

// ===== 5 个工具 - Mastra 的 createTool =====

const getCurrentTime = createTool({
    id: 'get_current_time',  // ⚠️ 注意:是 id 不是 name(与 OpenAI Agents SDK 不同)
    description: '获取当前时间,返回 ISO 8601 格式字符串',
    inputSchema: z.object({}),
    outputSchema: z.string(),
    execute: async () => new Date().toISOString(),
});

const listNotes = createTool({
    id: 'list_notes',
    description: '列出所有笔记的标题。当用户想知道有哪些笔记、看目录时使用。',
    inputSchema: z.object({}),
    outputSchema: z.string(),
    execute: async () => JSON.stringify(Object.keys(notes)),
});

const readNote = createTool({
    id: 'read_note',
    description: '读取指定标题的笔记内容。当用户想看某篇笔记具体内容时使用。',
    inputSchema: z.object({
        title: z.string().describe('笔记标题'),
    }),
    outputSchema: z.string(),
    execute: async ({ title }) => {
        if (!(title in notes)) {
            return `Error: 笔记 "${title}" 不存在。可用笔记: ${Object.keys(notes).join(', ')}`;
        }
        return notes[title];
    },
});

const searchNotes = createTool({
    id: 'search_notes',
    description: '搜索包含关键词的笔记。当用户想找某个 topic 的笔记时使用。',
    inputSchema: z.object({
        keyword: z.string().describe('搜索关键词'),
    }),
    outputSchema: z.string(),
    execute: async ({ keyword }) => {
        const keywordLower = keyword.toLowerCase();
        const matches = Object.entries(notes)
            .filter(([title, content]) =>
                title.toLowerCase().includes(keywordLower) ||
                content.toLowerCase().includes(keywordLower)
            )
            .map(([title]) => title);
        if (matches.length === 0) {
            return `Error: 未找到包含关键词 "${keyword}" 的笔记。可用笔记: ${Object.keys(notes).join(', ')}`;
        }
        return JSON.stringify(matches);
    },
});

const countWords = createTool({
    id: 'count_words',
    description: '统计文本字数。当用户问"这个/那段内容的字数"时使用。',
    inputSchema: z.object({
        text: z.string().describe('要统计字数的文本'),
    }),
    outputSchema: z.string(),
    execute: async ({ text }) => {
        if (!text) return 'Error: text 为空';
        return text.length.toString();
    },
});


// ===== Agent =====

const knowledgeAgent = new Agent({
    id: 'knowledgeAgent',
    name: 'knowledge-agent',
    instructions: '你是一个知识管理助手。请一步一步思考,不要遗漏任何细节。不要向用户提及具体工具名称。',
    model: 'deepseek/deepseek-v4-pro',  // ⚠️ Model Router 字符串,不是 model 对象
    tools: {  // ⚠️ 注意:tools 是对象不是数组!key 是工具变量名
        getCurrentTime,
        listNotes,
        readNote,
        searchNotes,
        countWords,
    },
});

// ===== Mastra 实例(全局注册中心) =====

export const mastra = new Mastra({
    agents: { knowledgeAgent },
    storage: new LibSQLStore({       // ← 新增
        id: 'mastra-storage',       // ← 加这一行
        url: 'file:./mastra.db',        // 本地 SQLite 文件
    }),
});