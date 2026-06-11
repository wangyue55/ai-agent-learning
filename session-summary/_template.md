---
date: YYYY-MM-DD
type: reading-note
tags: [Agent, AI-learning, <框架名>]
project: ai-agent-learning
status: active
---

# Session N: <主题>

> 阶段：<阶段名> | 时长：1h | 日期：YYYY-MM-DD

---

## 🎯 本节目标(回顾)

(开始 session 时设定的具体目标,完成后简单回看是否达成)

-

---

## 💡 学到的核心概念

(3-5 个 bullet,用自己的话说,**不要复制粘贴文档原文**。
能用一句话讲清楚一个概念,就说明真懂了。)

-
-
-

---

## 🔧 关键代码片段

(带注释,能直接复用。每段都附上"为什么这么写"的注解)

```typescript
// 示例:tool calling 的请求格式
// 为什么这么写:Claude API 期望 tools 数组里每个 tool 包含 name/description/input_schema
const tools = [
  {
    name: "search_notes",
    description: "Search through user's Obsidian notes",
    input_schema: { /* ... */ }
  }
];
```

---

## 🚧 踩坑记录

(这次卡住的地方 + 解决方法。**这部分是复习时最有价值的内容**)

### 坑 1：<简短描述>
- 现象:
- 原因:
- 解决方法:
- 教训:

### 坑 2：<简短描述>
- 现象:
- 原因:
- 解决方法:
- 教训:

---

## 🤔 我的疑问 / 还想深挖的

(暂时没搞清楚但不影响推进的问题。可以留作下次 session 开头解决,或者自己思考)

-
-

---

## 🆚 与已学内容的对比

(从 Session 3 开始填写,对比当前框架与之前学过的框架)

| 维度 | 本 Session 框架 | 上次的框架 |
|------|----------------|------------|
| 设计哲学 |  |  |
| 状态管理 |  |  |
| 工具集成 |  |  |
| 学习曲线 |  |  |

---

## 📋 下一步预告

- **Session N+1**：<下一节主题>
- 准备工作：<如需提前装包/读文档,在这里列出>

---

## 相关文件

- [[CLAUDE]] — 学习项目总指令
- [[session-(N-1)-xxx]] — 上一节
- [[session-(N+1)-xxx]] — 下一节(占位,完成后回填)
