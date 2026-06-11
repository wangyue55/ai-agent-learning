---
date: 2026-05-11
type: reading-note
tags: [Agent, AI-learning, tool-calling, ReAct, TypeScript]
project: ai-agent-learning
status: active
---

# Session 1: 手写 Agent loop 核心

> 阶段: 第一阶段(手写 Agent) | 时长: ~1h | 日期: 2026-05-11

---

## 🎯 本节目标(回顾)

用 50-80 行 TS 代码,**亲手**实现一个最小可工作的 Agent,能自主决定调工具、执行、推理,直到给最终答案。

- [x] 理解 tool calling 协议的本质
- [x] 理解 ReAct 循环的代码级实现
- [x] 理解 messages 数组在 loop 中的演化
- [x] 跑通多步工具调用("30 分钟后是几点?")

---

## 💡 学到的核心概念(7 条)

### 1. Tool calling 协议的本质

**不是 SDK 黑魔法,就是约定好的 JSON 协议**。完整流程:

```
1. Client 发: messages + tools(schema 描述)
2. Model 回: tool_calls(结构化 JSON,带 id、function name、arguments)
   ⚠️ Model 自己不能执行,只能"申请"
3. Client 执行对应函数,得到结果
4. Client 把结果作为 role='tool' 消息追加到 messages,再调 API
5. Model 看到结果,继续 tool_calls 或给最终答复
6. 直到 Model 不再返回 tool_calls 为止
```

**关键认知**:tool calling 不是"model 调用函数",而是 model **请求**你去调用,这是"协商"过程。
**Java 类比**:像 RPC,但通信介质是自然语言 + JSON schema,model 决定"调什么、传什么"基于语义理解。
**Agent 安全的第一道护城河**:决策和执行分离——你不会想让 LLM 直接 `rm -rf /`。

### 2. ReAct 循环 = Reason + Act 的代码实现

```
User: 30 分钟后是几点?
  ↓
[Iter 1] Reason: "先查当前时间"
         Act: get_current_time() → "...22:30..."
  ↓
[Iter 2] Reason: "再算 30 分钟后"
         Act: add_minutes("...22:30...", 30) → "...23:00..."
  ↓
[Iter 3] Reason: "够了,给答案"
         无 tool_calls,只有 content → 终止
```

**循环终止条件**:model 返回的 `tool_calls` 为 `null` / `undefined` / 空数组。
**不能看 content 判断**——content 和 tool_calls 可以共存(model 边讲思路边调工具)。

### 3. messages 数组在 loop 中的演化

每轮循环增加 1-2 条,**整个数组必须传给每次 API 调用**(model 是无状态的)。

| 阶段 | 新增的消息 |
|---|---|
| 初始 | `[{role:'system',...}, {role:'user',...}]` |
| Model 返回 tool_calls 后 | `+1` 条 `{role:'assistant', tool_calls:[...]}` |
| Client 执行工具后 | `+N` 条 `{role:'tool', tool_call_id:'...', content:'...'}` (每个 tool_call 一条) |
| Model 给最终答案后 | `+1` 条 `{role:'assistant', content:'...'}` (无 tool_calls) |

### 4. tool_call_id 是配对的协议契约

```typescript
// model 返回的 tool_call
{ id: 'call_xx', function: { name: '...', arguments: '...' } }

// client 回传的 tool result 消息
{ role: 'tool', tool_call_id: 'call_xx', content: '...' }
              //  ↑ 必须匹配
```

这是 OpenAI 协议规定的"哪个结果对哪次申请"的依据。

### 5. description 是 model 决策的核心依据

- description 影响 model **两个决策**:
  - **调不调这个工具**(空 description = model 读不懂用途,可能不调)
  - **怎么调(传什么参数)**
- **把 description 写好 ≈ 50% 的 Agent 工程**

### 6. system message 的特殊地位

- **不是必须加**——只有 user 也能跑
- 加了之后,**每次 API 调用 model 都看到这条全局规则**,行为更稳定
- LLM 训练时学到 system 角色的指令优先级**高于 user**
- 这是 prompt injection 防御的第一道防线
- "一步一步思考"等 CoT 提示词让 model 倾向于显式推理而非跳步

### 7. arguments 是 JSON 字符串,不是对象

```json
"arguments": "{\"iso_time\": \"...\", \"minutes\": 30}"
```

**为什么这么设计**:LLM 本质是 token 生成器,只能输出文本。Structured output 是"事后 parse"。
**实现影响**:每次拿到 tool_call 必须 `JSON.parse(toolCall.function.arguments)`。

---

## 🔧 关键代码片段

### 完整 agent.ts(约 80 行)

```typescript
import OpenAI from 'openai';
import 'dotenv/config';

const client = new OpenAI({
    apiKey: process.env.DEEPSEEK_API_KEY,
    baseURL: process.env.DEEPSEEK_BASE_URL,
});

const tools = [
    {
        type: 'function' as const,
        function: {
            name: 'get_current_time',
            description: '获取当前时间,返回 ISO 8601 格式字符串(如 2026-05-11T22:30:00.000Z)',
            parameters: {
                type: 'object',
                properties: {},
            },
        },
    },
    {
        type: 'function' as const,
        function: {
            name: 'add_minutes',
            description: '计算指定时间增加 minutes 分钟后的时间,返回 ISO 8601 格式字符串',
            parameters: {
                type: 'object',
                properties: {
                    iso_time: {
                        type: 'string',
                        description: '起始时间的 ISO 8601 字符串',
                    },
                    minutes: {
                        type: 'number',
                        description: '要增加的分钟数(可以为负数表示减少)',
                    },
                },
                required: ['iso_time', 'minutes'],
            },
        },
    },
];

function executeTool(name: string, args: any): string {
    if (name === 'get_current_time') {
        return new Date().toISOString();
    }
    if (name === 'add_minutes') {
        const d = new Date(args.iso_time);
        d.setMinutes(d.getMinutes() + args.minutes);
        return d.toISOString();
    }
    return `Unknown tool: ${name}`;
}

async function runAgent(userQuestion: string) {
    const messages: any[] = [
        { role: 'system', content: '你是一个 AI 助手,请一步一步思考,不要遗漏任何细节.' },
        { role: 'user', content: userQuestion },
    ];

    for (let iter = 0; iter < 10; iter++) {
        console.log(`\n=== Iteration ${iter + 1} ===`);

        const response = await client.chat.completions.create({
            model: 'deepseek-chat',
            messages,
            tools,
        });

        const assistantMessage = response.choices[0].message;
        console.log('Model 回复:', JSON.stringify(assistantMessage, null, 2));

        messages.push(assistantMessage);

        // 严谨写法:既检查 null/undefined,又检查空数组
        if (!assistantMessage.tool_calls || assistantMessage.tool_calls.length === 0) {
            console.log('\n>>> 最终回答:', assistantMessage.content);
            return;
        }

        for (const toolCall of assistantMessage.tool_calls) {
            const args = JSON.parse(toolCall.function.arguments);
            const result = executeTool(toolCall.function.name, args);
            console.log(`Tool ${toolCall.function.name}(${JSON.stringify(args)}) => ${result}`);

            messages.push({
                role: 'tool',
                tool_call_id: toolCall.id,
                content: result,
            });
        }
    }

    console.log('达到最大迭代次数,退出');
}

async function main() {
    await runAgent('30 分钟后是几点?');
}

main().catch(console.error);
```

### 测试运行结果(简化)

```
=== Iteration 1 ===
Model: "我先获取当前时间..." + tool_calls=[get_current_time]
Tool get_current_time({}) => 2026-05-11T09:36:12.546Z

=== Iteration 2 ===
Model: "当前时间..." + tool_calls=[add_minutes(iso_time, 30)]
Tool add_minutes({...}) => 2026-05-11T10:06:12.546Z

=== Iteration 3 ===
Model: "30 分钟后是 10:06 UTC / 18:06 北京时间"(无 tool_calls)
>>> 终止
```

---

## 🚧 踩坑记录

### 坑 1: JSON Schema 中 properties 字段值写成了字符串

- **现象**: 调 API 报错 `Invalid schema for function 'add_minutes': "string" is not of types "boolean", "object"`
- **错误代码**:
  ```typescript
  properties: {
      iso_time: 'string',     // ❌
      minutes: 'number'        // ❌
  }
  ```
- **原因**: JSON Schema 规范要求 `properties` 里每个字段值是**对象**(或 boolean),用来描述字段的 type / description / 约束。我误把"字段类型"直接当成 properties 的值
- **解决**:
  ```typescript
  properties: {
      iso_time: { type: 'string', description: '...' },     // ✅
      minutes: { type: 'number', description: '...' }
  }
  ```
- **教训**:
  1. 学会读 API 错误信息——DeepSeek 直接告诉了"string is not of types boolean, object",这是定位 bug 的关键线索
  2. JSON Schema 是 LLM 时代的"接口契约",必须熟悉它的基本语法
  3. **description 不只是给人看的,是给 model 看的**。它影响 model 调不调这个工具、传什么参数

### 坑 2: tool_calls 边界检查不够严谨

- **代码**:
  ```typescript
  if (!assistantMessage.tool_calls) { ... }
  ```
- **风险**: `tool_calls` 理论上可能是空数组 `[]`,空数组 `!` 检查为 false,会进入 for 循环但啥也不做,然后调下一次 API,可能造成空转循环
- **严谨写法**:
  ```typescript
  if (!assistantMessage.tool_calls || assistantMessage.tool_calls.length === 0) { ... }
  ```
- **Java 类比**: 像 `if (list != null)` 不够,需要 `if (list != null && !list.isEmpty())`
- **教训**: 凡是接收来自外部(API、用户输入)的"列表",都要同时考虑 null 和空数组两种情况

---

## 🤔 三个考问 + 答案(自我巩固用)

**Q1: system message 在 Agent loop 里起什么作用?**

- system 不是必须加,只有 user 也能跑
- 加了之后每次 API 调用 model 都看到这条全局规则,行为更稳定
- system 的优先级在训练时被设定为高于 user——这是 prompt injection 防御的第一道防线
- "一步一步思考"等 CoT 提示词让 model 更倾向于显式推理

**Q2: 如果 add_minutes 的 description 是空字符串,会怎样?**

- 最严重的情况不是"传错参数",而是 **model 根本不调这个工具**——因为读不懂它用途
- Model 可能选择:只用 get_current_time,然后语言描述"30 分钟后大概是..."而不算精确
- description 是 model 选工具的唯一依据,把它写好 ≈ 50% 的 Agent 工程

**Q3: Model 凭什么"决定"不再调工具?如果强迫它多调会怎样?**

- Model 根据 messages 里的全部历史信息,判断是否已有足够信息回答
- 强迫它多调可能听话也可能不听,**严重副作用是混淆**——比如三次 get_current_time 返回三个不同时间,后续 add_minutes 不知道用哪个
- **Agent 可控性来自"工具设计 + prompt 设计"组合**。要 model 调多次的更可靠做法是改工具(让工具接受 `samples` 参数),而不是 prompt 命令

---

## 🆚 与已学内容的对比

(第一节手写,无对比;Session 3 起开始填)

---

## 📋 下一步预告

**Session 2: 扩展 + 知识管理 Agent 雏形**

- 给 Agent 加更多工具(3-5 个),体验多工具时 model 的工具选择行为
- **错误处理**:工具调用失败时怎么办(model 传错参数、工具内部异常)
- 把工具改成"读 Obsidian 文件",做出知识管理 Agent 的最简雏形
- 这一节的雏形是后续 4 节框架对比(LangGraph / OpenAI Agents / Mastra / Pydantic AI)的**基准**——每个框架都会用相同需求重写一次
- 协作模式仍为第一阶段规则:Claude Code 不直接生成 loop 代码

---

## 相关文件

- [[CLAUDE]] — 学习项目总指令
- [[session-0-setup]] — 上一节(工程化基础)
- [[session-2-agent-extended]] — 下一节(占位,完成后回填)
- 代码产出: `code/stage1-handwritten/agent.ts`
