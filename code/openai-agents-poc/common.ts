import OpenAI from 'openai';
import { tool, OpenAIChatCompletionsModel } from '@openai/agents';
import { z } from 'zod';
import 'dotenv/config';

// ===== Mock notes (与之前完全一致) =====
export const notes: Record<string, string> = {
    'Python 入门': 'Python 是一门动态类型的解释型语言,语法简洁。核心数据结构有 list、dict、tuple、set。',
    'TypeScript 基础': 'TypeScript 在 JS 基础上引入了静态类型系统。核心特性 interface、Type Alias、Generics。strict 模式能避免运行时 undefined 错误。',
    'React 状态管理': '局部状态推荐 useState 或 useReducer;跨组件用 Context API 或 Zustand/Redux。单向数据流。',
    'Git 工作流': 'Feature Branch 模式。PR/Code Review。merge vs rebase。squash 合并琐碎记录。',
    'AI Agent 设计原则': '核心框架由 Planning、Memory、Tool Use 组成。ReAct 模式。RAG 检索增强。Function Calling。',
};

// ===== 5 个工具 - 用 Zod 写 schema =====

export const getCurrentTime = tool({
    name: 'get_current_time',
    description: '获取当前时间,返回 ISO 8601 格式字符串',
    parameters: z.object({}),  // 无参数,空 object
    async execute() {
        return new Date().toISOString();
    },
});

export const listNotes = tool({
    name: 'list_notes',
    description: '列出所有笔记的标题。当用户想知道有哪些笔记、看目录时使用。',
    parameters: z.object({}),
    async execute() {
        return JSON.stringify(Object.keys(notes));
    },
});

export const readNote = tool({
    name: 'read_note',
    description: '读取指定标题的笔记内容。当用户想看某篇笔记具体内容时使用。',
    parameters: z.object({
        title: z.string().describe('笔记标题'),
    }),
    async execute({ title }) {  // ← title 自动推导为 string,完全类型安全
        if (!(title in notes)) {
            return `Error: 笔记 "${title}" 不存在。可用笔记: ${Object.keys(notes).join(', ')}`;
        }
        return notes[title];
    },
});

export const searchNotes = tool({
    name: 'search_notes',
    description: '搜索包含关键词的笔记。当用户想找某个 topic 的笔记时使用。',
    parameters: z.object({
        keyword: z.string().describe('搜索关键词'),
    }),
    async execute({ keyword }) {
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

export const countWords = tool({
    name: 'count_words',
    description: '统计文本字数。当用户问"这个/那段内容的字数"时使用。',
    parameters: z.object({
        text: z.string().describe('要统计字数的文本'),
    }),
    async execute({ text }) {
        if (!text) {
            return 'Error: text 为空';
        }
        return text.length.toString();
    },
});

export const allTools = [getCurrentTime, listNotes, readNote, searchNotes, countWords];

// ===== DeepSeek model =====
// 用 OpenAIChatCompletionsModel 包装一个指向 DeepSeek 的 client

const deepseekClient = new OpenAI({
    apiKey: process.env.DEEPSEEK_API_KEY,
    baseURL: process.env.DEEPSEEK_BASE_URL,
});

export const model = new OpenAIChatCompletionsModel(
    deepseekClient,
    'deepseek-chat'
);