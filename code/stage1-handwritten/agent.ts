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
                properties: {},  // 此工具无参数
            },
        },
    },
    {
        type: 'function' as const,
        function: {
            name: 'add_minutes',
            description: '计算指定时间增加nunmber minutes 分钟后的时间,返回 ISO 8601 格式字符串',
            parameters: {
                type: 'object',
                properties: {
                    iso_time: {
                        type: 'string',
                        description: '起始时间的 ISO 8601 字符串,例如 2026-05-11T22:30:00.000Z',
                    },
                    minutes: {
                        type: 'number',
                        description: '要增加的分钟数(可以为负数表示减少)',
                    },
                },
                required: ['iso_time', 'minutes']
            },
        },
    }
];

function executeTool(name: string, args: any): string {
    if (name === 'get_current_time') {
        // TODO: 返回当前时间的 ISO 字符串
        return new Date().toISOString()
    }
    if (name === 'add_minutes') {
        // TODO: 把 args.iso_time 当起点,加上 args.minutes 分钟,返回新的 ISO 字符串
        const d = new Date(args.iso_time);
        d.setMinutes(d.getMinutes() + args.minutes);
        return d.toISOString()
    }
    return `Unknown tool: ${name}`;
}

async function runAgent(userQuestion: string) {
    // 第一步:初始化 messages 数组
    // TODO 3.1: messages 数组的第一条应该是什么?
    const messages: any[] = [
        { role: 'system', content: '你是一个AI助手,请一步一步思考,不要遗漏任何细节.' },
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
    await runAgent('30 分钟后是几点?');
}

main().catch(console.error);