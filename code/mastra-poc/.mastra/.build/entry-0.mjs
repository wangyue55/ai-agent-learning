import { Mastra } from '@mastra/core';
import { Agent } from '@mastra/core/agent';
import { createTool } from '@mastra/core/tools';
import { z } from 'zod';
import { LibSQLStore } from '@mastra/libsql';

"use strict";
const notes = {
  "Python \u5165\u95E8": "Python \u662F\u4E00\u95E8\u52A8\u6001\u7C7B\u578B\u7684\u89E3\u91CA\u578B\u8BED\u8A00,\u8BED\u6CD5\u7B80\u6D01\u3002\u6838\u5FC3\u6570\u636E\u7ED3\u6784\u6709 list\u3001dict\u3001tuple\u3001set\u3002",
  "TypeScript \u57FA\u7840": "TypeScript \u5728 JS \u57FA\u7840\u4E0A\u5F15\u5165\u4E86\u9759\u6001\u7C7B\u578B\u7CFB\u7EDF\u3002\u6838\u5FC3\u7279\u6027 interface\u3001Type Alias\u3001Generics\u3002strict \u6A21\u5F0F\u80FD\u907F\u514D\u8FD0\u884C\u65F6 undefined \u9519\u8BEF\u3002",
  "React \u72B6\u6001\u7BA1\u7406": "\u5C40\u90E8\u72B6\u6001\u63A8\u8350 useState \u6216 useReducer;\u8DE8\u7EC4\u4EF6\u7528 Context API \u6216 Zustand/Redux\u3002\u5355\u5411\u6570\u636E\u6D41\u3002",
  "Git \u5DE5\u4F5C\u6D41": "Feature Branch \u6A21\u5F0F\u3002PR/Code Review\u3002merge vs rebase\u3002squash \u5408\u5E76\u7410\u788E\u8BB0\u5F55\u3002",
  "AI Agent \u8BBE\u8BA1\u539F\u5219": "\u6838\u5FC3\u6846\u67B6\u7531 Planning\u3001Memory\u3001Tool Use \u7EC4\u6210\u3002ReAct \u6A21\u5F0F\u3002RAG \u68C0\u7D22\u589E\u5F3A\u3002Function Calling\u3002"
};
const getCurrentTime = createTool({
  id: "get_current_time",
  // ⚠️ 注意:是 id 不是 name(与 OpenAI Agents SDK 不同)
  description: "\u83B7\u53D6\u5F53\u524D\u65F6\u95F4,\u8FD4\u56DE ISO 8601 \u683C\u5F0F\u5B57\u7B26\u4E32",
  inputSchema: z.object({}),
  outputSchema: z.string(),
  execute: async () => (/* @__PURE__ */ new Date()).toISOString()
});
const listNotes = createTool({
  id: "list_notes",
  description: "\u5217\u51FA\u6240\u6709\u7B14\u8BB0\u7684\u6807\u9898\u3002\u5F53\u7528\u6237\u60F3\u77E5\u9053\u6709\u54EA\u4E9B\u7B14\u8BB0\u3001\u770B\u76EE\u5F55\u65F6\u4F7F\u7528\u3002",
  inputSchema: z.object({}),
  outputSchema: z.string(),
  execute: async () => JSON.stringify(Object.keys(notes))
});
const readNote = createTool({
  id: "read_note",
  description: "\u8BFB\u53D6\u6307\u5B9A\u6807\u9898\u7684\u7B14\u8BB0\u5185\u5BB9\u3002\u5F53\u7528\u6237\u60F3\u770B\u67D0\u7BC7\u7B14\u8BB0\u5177\u4F53\u5185\u5BB9\u65F6\u4F7F\u7528\u3002",
  inputSchema: z.object({
    title: z.string().describe("\u7B14\u8BB0\u6807\u9898")
  }),
  outputSchema: z.string(),
  execute: async ({
    title
  }) => {
    if (!(title in notes)) {
      return `Error: \u7B14\u8BB0 "${title}" \u4E0D\u5B58\u5728\u3002\u53EF\u7528\u7B14\u8BB0: ${Object.keys(notes).join(", ")}`;
    }
    return notes[title];
  }
});
const searchNotes = createTool({
  id: "search_notes",
  description: "\u641C\u7D22\u5305\u542B\u5173\u952E\u8BCD\u7684\u7B14\u8BB0\u3002\u5F53\u7528\u6237\u60F3\u627E\u67D0\u4E2A topic \u7684\u7B14\u8BB0\u65F6\u4F7F\u7528\u3002",
  inputSchema: z.object({
    keyword: z.string().describe("\u641C\u7D22\u5173\u952E\u8BCD")
  }),
  outputSchema: z.string(),
  execute: async ({
    keyword
  }) => {
    const keywordLower = keyword.toLowerCase();
    const matches = Object.entries(notes).filter(([title, content]) => title.toLowerCase().includes(keywordLower) || content.toLowerCase().includes(keywordLower)).map(([title]) => title);
    if (matches.length === 0) {
      return `Error: \u672A\u627E\u5230\u5305\u542B\u5173\u952E\u8BCD "${keyword}" \u7684\u7B14\u8BB0\u3002\u53EF\u7528\u7B14\u8BB0: ${Object.keys(notes).join(", ")}`;
    }
    return JSON.stringify(matches);
  }
});
const countWords = createTool({
  id: "count_words",
  description: '\u7EDF\u8BA1\u6587\u672C\u5B57\u6570\u3002\u5F53\u7528\u6237\u95EE"\u8FD9\u4E2A/\u90A3\u6BB5\u5185\u5BB9\u7684\u5B57\u6570"\u65F6\u4F7F\u7528\u3002',
  inputSchema: z.object({
    text: z.string().describe("\u8981\u7EDF\u8BA1\u5B57\u6570\u7684\u6587\u672C")
  }),
  outputSchema: z.string(),
  execute: async ({
    text
  }) => {
    if (!text) return "Error: text \u4E3A\u7A7A";
    return text.length.toString();
  }
});
const knowledgeAgent = new Agent({
  name: "knowledge-agent",
  instructions: "\u4F60\u662F\u4E00\u4E2A\u77E5\u8BC6\u7BA1\u7406\u52A9\u624B\u3002\u8BF7\u4E00\u6B65\u4E00\u6B65\u601D\u8003,\u4E0D\u8981\u9057\u6F0F\u4EFB\u4F55\u7EC6\u8282\u3002\u4E0D\u8981\u5411\u7528\u6237\u63D0\u53CA\u5177\u4F53\u5DE5\u5177\u540D\u79F0\u3002",
  model: "deepseek/deepseek-v4-pro",
  // ⚠️ Model Router 字符串,不是 model 对象
  tools: {
    // ⚠️ 注意:tools 是对象不是数组!key 是工具变量名
    getCurrentTime,
    listNotes,
    readNote,
    searchNotes,
    countWords
  }
});
const mastra = new Mastra({
  agents: {
    knowledgeAgent
  },
  storage: new LibSQLStore({
    // ← 新增
    id: "mastra-storage",
    // ← 加这一行
    url: "file:./mastra.db"
    // 本地 SQLite 文件
  })
});

export { mastra };
