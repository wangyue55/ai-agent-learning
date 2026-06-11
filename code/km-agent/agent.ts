import OpenAI from 'openai';
import 'dotenv/config';

const notes: Record<string, string> = {
    'Python 入门':
        'Python 是一门动态类型的解释型语言,语法简洁。核心数据结构有 list、dict、tuple、set。用 def 定义函数,用 class 定义类。最适合做脚本、数据分析、AI 应用。',

    'TypeScript 基础':
        'TypeScript 在 JS 基础上引入了静态类型系统。核心特性包括 interface 接口定义、Type Alias 类型别名以及强大的 Generics 泛型。通过编译器配置 strict 模式，能有效避免运行时的 undefined 错误，配合 Utility Types 如 Partial 和 Omit 可极大提升开发效率。',

    'React 状态管理':
        'React 状态管理经历了从类组件到 Hooks 的演变。局部状态推荐使用 useState 或 useReducer；跨组件逻辑则常借助 Context API 实现“依赖注入”。对于复杂的大型应用，可以使用 Zustand 或 Redux 等外部状态库，遵循“单向数据流”原则，确保 UI 与数据状态同步。',

    'Git 工作流':
        '高效的 Git 工作流通常采用 Feature Branch 模式。开发人员在独立分支提交代码，通过 Pull Request (PR) 进行 Code Review。需熟练掌握 merge 与 rebase 的区别：前者保留完整的历史拓扑，后者提供更整洁的线性提交历史。上线前建议执行 squash 操作合并琐碎记录。',

    'AI Agent 设计原则':
        '现代 AI Agent 的核心框架由 Planning（规划）、Memory（记忆）和 Tool Use（工具调用）组成。设计上常采用 ReAct 模式进行推理与行动的循环。长期记忆通常依赖 RAG 检索增强技术，而短期记忆则通过 Context Window 管理。通过 Function Calling 赋予模型操作外部 API 的能力。',
};

const client = new OpenAI({
    apiKey: process.env.DEEPSEEK_API_KEY,
    baseURL: process.env.DEEPSEEK_BASE_URL,
});

const tools = [
    {
        type: 'function' as const,
        function: {
            name: 'get_current_time',
            description: '获取当前时间,返回 ISO 8601 格式字符串',
            parameters: { type: 'object', properties: {} },
        },
    },
    {
        type: 'function' as const,
        function: {
            name: 'list_notes',
            description: '列出所有笔记的标题。当用户想知道有哪些笔记、看目录时使用。',
            parameters: { type: 'object', properties: {} },
        },
    },

    {
        type: 'function' as const,
        function: {
            name: 'read_note',
            description: '读取指定标题的笔记内容。当用户想看某篇笔记具体内容时使用。',
            parameters: {
                type: 'object',
                properties: { title: { type: 'string', description: '笔记标题' } },
                required: ['title'],
            },
        },
    },
    {
        type: 'function' as const,
        function: {
            name: 'search_notes',
            description: '搜索包含关键词的笔记。当用户想找某个 topic 的笔记时使用。',
            parameters: {
                type: 'object',
                properties: { keyword: { type: 'string', description: '搜索关键词' } },
                required: ['keyword'],
            },
        },
    },
    {
        type: 'function' as const,
        function: {
            name: 'count_words',
            description: '统计文本字数。当用户问“这个/那段内容的字数”时使用。',
            parameters: {
                type: 'object',
                properties: { text: { type: 'string', description: '要统计字数的文本' } },
                required: ['text'],
            },
        },
    }
];

function executeTool(name: string, args: any): string {
    try {
        if (name === 'get_current_time') {
            return new Date().toISOString();
        }

        if (name === 'list_notes') {
            // 工具返回必须是 string!数组要序列化
            return JSON.stringify(Object.keys(notes));
        }

        if (name === 'read_note') {
            // 错误处理的示范:笔记不存在时,返回带"补救线索"的错误字符串
            const content = notes[args.title];
            if (!content) {
                return `Error: 未找到包含关键词 "${args.title}" 的笔记。可用笔记: ${Object.keys(notes).join(', ')}`;
            }
            return content;
        }

        if (name === 'search_notes') {
            // TODO 3.1: 在 notes 里搜 keyword
            //   - 搜索范围:标题 + 正文都要查
            //   - 命中:返回命中的标题数组(记得 JSON.stringify)
            //   - 无命中:返回错误字符串,告诉 model 没找到 + 当前所有可搜的笔记标题
            const keyword = args.keyword;
            const matches: string[] = [];
            for (const title in notes) {
                const content = notes[title];
                if (title.toLowerCase().includes(keyword.toLowerCase()) || content.toLowerCase().includes(keyword.toLowerCase())) {
                    matches.push(title);
                }
            }
            if (matches.length === 0) {
                return `Error: 无法搜索到包含关键字 "${keyword}" 的笔记。可用笔记: ${Object.keys(notes).join(', ')}`;
            }
            return JSON.stringify(matches);
        }

        if (name === 'count_words') {
            // TODO 3.2: 统计 args.text 的字数
            //   - 实现你自己定:可以 text.length(字符数),也可以更精细
            //   - 注意:返回必须是 string,数字记得 .toString()
            //   - 思考:text 为空字符串时算不算"错误"?算的话怎么处理?
            const text = args.text || '';
            if (!text) {
                return 'text 为空,无法统计字数。';
            }
            return text.length.toString();
        }

        return `Error: unknown tool ${name}`;
    } catch (e) {
        return `Error executing ${name}: ${(e as Error).message}`;
    }
}
async function runAgent(userQuestion: string) {
    // 第一步:初始化 messages 数组
    // TODO 3.1: messages 数组的第一条应该是什么?
    const messages: any[] = [
        { role: 'system', content: '你是一个 AI 助手,请一步一步思考,不要遗漏任何细节。**不要向用户提及具体工具名称**,用自然语言描述你能做什么。' },
        { role: 'user', content: userQuestion },
    ];

    // 第二步:进入循环(上限 10 次保护,避免 model 无限调工具)
    for (let iter = 0; iter < 10; iter++) {
        console.log(`\n=== Iteration ${iter + 1} ===`);

        // 第三步:调 API
        // TODO 3.2: 传 model、messages、tools 三个字段
        const response = await client.chat.completions.create({
            model: 'deepseek-chat',
            messages: messages,
            tools: tools,
        });

        // 第四步:取出 model 这一轮的回复
        const assistantMessage = response.choices[0].message;
        console.log('Model 回复:', JSON.stringify(assistantMessage, null, 2));

        // 第五步:把 model 的回复 push 进 messages
        // TODO 3.3: 这一步必须做,否则下次循环 model 看不到自己上轮说的话
        messages.push(assistantMessage);

        // 第六步:判断是否结束
        // TODO 3.4: 如果 assistantMessage 没有 tool_calls(或为空数组),说明 model 给最终答案了
        //          打印 assistantMessage.content,然后 return
        if (!assistantMessage.tool_calls || assistantMessage.tool_calls.length === 0) {
            console.log('\n>>> 最终回答:', assistantMessage.content);
            return;
        }

        // 第七步:遍历每个 tool_call,执行它,把结果 push 回 messages
        for (const toolCall of assistantMessage.tool_calls!) {
            if (toolCall.type !== 'function') continue;

            // TODO 3.5: 解析 arguments(注意它是 JSON 字符串,要 JSON.parse)
            const args = JSON.parse(toolCall.function.arguments);

            // TODO 3.6: 调 executeTool 拿到结果
            const result = executeTool(toolCall.function.name, args);

            console.log(`Tool ${toolCall.function.name}(${JSON.stringify(args)}) => ${result}`);

            // TODO 3.7: 把结果作为 'tool' 角色的消息 push 回 messages
            //          必须三个字段:role='tool',tool_call_id=<匹配 toolCall.id>,content=<result>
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
    const question = process.argv[2] || '我有哪些笔记?';
    await runAgent(question);
}

main().catch(console.error);