---
date: 2026-05-11
type: reading-note
tags: [Agent, AI-learning, error-handling, multi-tool, ReAct, TypeScript]
project: ai-agent-learning
status: active
---

# Session 2: 扩展 + 知识管理 Agent 雏形

> 阶段: 第一阶段(手写 Agent) | 时长: ~1h | 日期: 2026-05-11

---

## 🎯 本节目标(回顾)

把 Session 1 的 2 工具 Agent 扩展为 5 工具的"知识管理 Agent 雏形",学习**多工具选择**和**错误处理**两大核心。

- [x] 5 个工具的设计与实现(list_notes / read_note / search_notes / count_words / get_current_time)
- [x] 错误处理"返回字符串而非抛异常"的核心模式
- [x] 多步组合调用(read → count 链式)
- [x] 跑通失败处理、工具无关性、能力边界等关键测试
- [x] 形成后续 4 节框架对比的"基准实现"

---

## 💡 学到的核心概念(9 条)

### 1. 多工具时 description 决定选择

5 个工具混着放,model 凭 description 判断"该用哪个"。"现在几点"不会去查笔记,"我有哪些笔记"不会查时间。**description 是 model 选工具的唯一依据**——这条认知 Session 1 学过,Session 2 在多工具场景里被反复验证。

### 2. 多步组合的链式调用

read_note → count_words 这种"上游结果喂下游"的模式,是真正的 ReAct 价值所在。**单工具单步是 hello world,组合才是真实场景**。

### 3. 错误处理核心原则:`return "Error: ..."` 不要 throw

工具失败的 3 种情况:
- 参数错误(model 传错)
- 工具内部异常(IO / network)
- 业务逻辑失败(查询无结果)

**所有情况都该 try-catch 内化,返回错误描述字符串**,让 model 看到、理解、自救。

```typescript
function executeTool(name: string, args: any): string {
  try {
    if (name === 'read_note') {
      const content = notes[args.title];
      if (!content) {
        return `Error: 笔记 "${args.title}" 不存在。可用笔记: ${Object.keys(notes).join(', ')}`;
        //     ↑ 关键:错误信息要带"补救线索"
      }
      return content;
    }
    // ...
  } catch (e) {
    return `Error executing ${name}: ${(e as Error).message}`;
  }
}
```

**反模式**:
- ❌ `throw new Error(...)` → 程序崩溃或 model 卡住
- ❌ `return "Error"` → model 不知所措
- ❌ `return null` → 类型问题 + 同上
- ✅ `return "Error: 具体描述 + 补救建议"`

**Java 类比**:像 Rust/Kotlin 的 `Result<T, E>` 风格,不抛异常,把错误信息作为数据返回。LLM 时代这个模式格外有效,因为 model 能读懂自然语言错误。

### 4. 错误信息 = prompt 工程的延伸

错误文案要**精确描述发生了什么**,并带**补救线索**(可用资源、建议下一步)。

文案错位的错误会误导 model。比如把 `search_notes` 的"无命中"写成 `笔记 "X" 不存在`——keyword 不是笔记标题,文案误导。生产代码该改成 `未找到包含关键词 "X" 的笔记`。

### 5. 没有 tool_calls 也是一种决策

Model 可以判断"工具不够"并诚实声明能力边界,而不是瞎调凑数。这就是 graceful degradation。

(验证案例见下方"自创实验"——问"如何新建笔记")

### 6. Agent 能力 = 工具集能力,没有魔法

想让 Agent 能"新建笔记",必须给一个 `create_note(title, content)` 工具,并在内部真的写文件。LLM 不会"自己想办法"——它的实际能力被 tools schema 严格限定。

**这条原则会贯穿所有 Agent 框架**(LangGraph / OpenAI Agents / Mastra / Pydantic AI 都一样)。

### 7. Model 知道自己能力边界

通过 tools schema,model 形成"我能做什么、不能做什么"的自我认知。**ReAct 的暗含前提**:既能选工具,也能选择"不调工具"。

### 8. System prompt 控制行为边界

比如在 system 里加"不要向用户提及具体工具名称",可以防止内部技术细节(如 `list_notes`、`read_note`)泄露给最终用户。Production Agent 通常需要这种"去技术化"包装。

### 9. toolCall.type 防御性检查(意外的好实践)

```typescript
for (const toolCall of assistantMessage.tool_calls!) {
    if (toolCall.type !== 'function') continue;
    // ...
}
```

OpenAI 协议里 `tool_calls[].type` 目前只有 `'function'`,但未来会扩展(MCP tool / computer use 等)。提前 `continue` 既是类型安全(TS 能 narrow 类型),也是向前兼容。**这是 Java 工程师的直觉迁移过来的好实践**——"接口未来可能扩展,提前防御"。

---

## 🔧 关键代码片段

### Mock notebook 数据

```typescript
const notes: Record<string, string> = {
  'Python 入门': '...动态类型解释型语言,核心数据结构 list/dict/tuple/set...',
  'TypeScript 基础': '...静态类型系统,interface/Type Alias/Generics,strict 模式...',
  'React 状态管理': '...类组件到 Hooks,useState/useReducer,Context API,Zustand/Redux...',
  'Git 工作流': '...Feature Branch,PR/Code Review,merge vs rebase,squash...',
  'AI Agent 设计原则': '...Planning/Memory/Tool Use,ReAct,RAG,Function Calling...',
};
```

### 5 个工具的 schema 关键点

| 工具 | description 关键词 |
|---|---|
| `list_notes` | "列出所有笔记的标题。当用户想知道有哪些笔记、看目录时使用。" |
| `read_note` | "读取指定标题的笔记内容。当用户想看某篇笔记具体内容时使用。" |
| `search_notes` | "搜索包含关键词的笔记。当用户想找某个 topic 的笔记时使用。" |
| `count_words` | "统计文本字数。当用户问'这个/那段内容的字数'时使用。" |
| `get_current_time` | (复用 Session 1) |

**Schema 共性**:description = "做什么 + 何时用",这是 model 选工具的决策依据。

### executeTool 错误处理示范(`read_note`)

```typescript
if (name === 'read_note') {
  const content = notes[args.title];
  if (!content) {
    return `Error: 笔记 "${args.title}" 不存在。可用笔记: ${Object.keys(notes).join(', ')}`;
  }
  return content;
}
```

### main 接受命令行参数

```typescript
async function main() {
  const question = process.argv[2] || '我有哪些笔记?';
  await runAgent(question);
}
```

跑法:`pnpm agent "和 React 有关的笔记有几篇?"`

---

## 🚧 踩坑记录 / 设计争议

### 坑 1: `tsx: command not found`

- **现象**: 直接 `tsx agent.ts ...` 报 "command not found"
- **原因**: tsx 是项目本地依赖(`node_modules/.bin/tsx`),不在 shell PATH
- **解决**: 用 `pnpm tsx ...` 或 `pnpm agent "..."`(走 package.json 的 scripts)
- **Java 类比**: 像 Maven plugin 不能裸命令调用,必须通过 `mvn xxx:yyy`
- **教训**: Node 默认"每个项目自己一份依赖"——工程化哲学和 Java 全局仓库相反

### 设计争议 1: search_notes 错误信息文案

- **现象**: 写成了 `Error: 笔记 "${keyword}" 不存在`,但 keyword 是搜索词不是笔记标题
- **影响**: Model 没被误导(它从可用笔记列表里推断了),但**文案错位是隐患**——在更复杂场景里可能让 model 选错下一步
- **改进**: `Error: 未找到包含关键词 "${keyword}" 的笔记。可用笔记: ...`
- **教训**: **错误信息是 prompt 工程的延伸**,文案必须精确

### 设计争议 2: count_words 把"空字符串"当 Error 是否合理

- **代码**:
  ```typescript
  if (!text) { return 'Error: text 为空'; }
  ```
- **争议**: 空字符串的字数本来是 0,不是 Error;但严格防御 model 误传也是合理的
- **更细致的写法**:
  ```typescript
  if (text === undefined || text === null) {
    return `Error: text 参数缺失`;  // 真的 error
  }
  return text.length.toString();   // 空字符串 → "0"
  ```
- **教训**: "什么算 error"是设计决策,要看你想要"宽容"还是"严格"

### 设计争议 3: Model 暴露了内部工具名

- **现象**: Model 在用户回答中说"使用 **list_notes** 工具"——技术细节泄露
- **改进**: System prompt 加"不要向用户提及具体工具名称,用自然语言描述能做什么"
- **Java 类比**: 像 REST API 把内部 SQL 报错抛给用户,泄露实现细节
- **教训**: Production Agent 的 system prompt 需要"去技术化"包装

---

## 🌟 经典案例:失败处理实战

### 案例 A:"读一下 Java 教程"——Model 的失败自救

**输入**: `pnpm agent "读一下 Java 教程"`

#### Iteration 1:Model 的"防御性工具选择"

```json
{
  "content": "好的,我先查看一下笔记目录,看看有哪些与 Java 教程相关的笔记。",
  "tool_calls": [{ "function": { "name": "search_notes", "arguments": "{\"keyword\": \"Java 教程\"}" }}]
}
```

**亮点**: 你问"读",model 却选了 **search 而不是 read**。原因是 read_note 要求精确标题匹配,model 选择"先探测再读"——这是它学到的**生产级谨慎策略**。

**代价**: 多一次 API 调用,延迟增加。

#### 工具返回 Error 字符串

```
Error: 笔记 "Java 教程" 不存在。可用笔记: Python 入门, TypeScript 基础, React 状态管理, Git 工作流, AI Agent 设计原则
```

#### Iteration 2:Model 自动从错误信息里"提取补救线索"

Model 没死板报错,反而:
- 把可用笔记列表整理成 **markdown 表格**
- 主动给 **3 个 follow-up 建议**
- 询问用户意图("你希望怎么做呢?")

这就是 **conversational repair**(对话修复)——失败不是终点,是新的对话起点。

#### 这个案例验证了 4 条核心认知

1. 错误处理"返回字符串"原则 ✅
2. 错误信息要带"补救线索" ✅
3. Model 的能力边界自我认知 ✅
4. graceful degradation(优雅降级) ✅

---

### 案例 B:"我如何新建一篇笔记?"——自创实验,Agent 能力边界探索

**输入**: `pnpm agent "我如何新建一篇笔记,我的笔记保存在哪里?"`

**Model 的回应**(简化):
- 诚实声明"我没有新建笔记的工具,无法访问文件系统"
- 列出能做的事(查看 / 读取 / 搜索)
- 明确指出做不到的事
- 给出建议(让我整理内容你手动保存 / 问管理员 / 先看现有笔记)
- 主动询问 follow-up

#### 这个案例验证了

1. **Model 知道自己能力边界**——形成"工具集合够不够"的判断
2. **没有 tool_calls 也是一种 agentic 决策**——主动声明 vs 瞎调凑数
3. **Agent 能力 = 工具集能力,没有魔法**——想让它能写,就必须给写工具

---

## 🆚 与已学内容的对比

(Session 3 起开始填,目前是基准)

---

## 📋 这一节的"基准价值"

本节的 `agent.ts` 是后续 4 节(Session 3-6)横向对比的**基准实现**。后续每个框架都会用**同样的 5 个工具 + 知识管理场景**重写:

- **Session 3**: LangGraph(Python)—— 显式图/状态机派
- **Session 4**: OpenAI Agents SDK(TS)—— SDK 化最小原语派
- **Session 5**: Mastra(TS)—— TS 原生工程化派
- **Session 6**: Pydantic AI 速览 + 横向对比

对比的有效性来自基准的稳定性。**本节代码留作"对照组",不再改动**。

---

## 📋 下一步预告

**Session 3: LangGraph(Python)—— 显式图/状态机派**

- 切到 Python(LangGraph Python 生态远强于 TS)
- 学的不是"另一个 SDK",而是"**把 Agent 看成有向图**"的思路转换
- 重点对比:LangGraph 的 State、Node、Edge 比手写 loop 多了什么、抽象了什么、什么时候这种抽象有价值
- 用同样的 5 个工具 + 知识管理场景重写
- 第一次会被 LangGraph 概念量惊到,但你有 Session 2 的对照组,不会"雾里看花"

**建议中间隔半天到一天**,让手写的肌肉记忆沉淀,再去看框架的抽象会更有感觉。

---

## 相关文件

- [[CLAUDE]] — 学习项目总指令
- [[session-1-agent-loop]] — 上一节(Agent loop 核心)
- [[session-3-langgraph]] — 下一节(占位,完成后回填)
- 代码产出: `code/stage1-handwritten-v2/agent.ts`
