import { Agent, run } from '@openai/agents';
import { allTools, model } from './common';
import { Agent, run, setTracingDisabled } from '@openai/agents';

setTracingDisabled(true);  // 禁用 tracing,警告消失

const agent = new Agent({
    name: 'Knowledge Assistant',
    instructions: '你是一个知识管理助手。请一步一步思考,不要遗漏任何细节。不要向用户提及具体工具名称。',
    model,
    tools: allTools,
});

async function main() {
    const question = process.argv[2] || '我有哪些笔记?';
    console.log(`\n>>> 用户问: ${question}\n`);

    const result = await run(agent, question);

    console.log('='.repeat(60));
    console.log('最终回答:');
    console.log('='.repeat(60));
    console.log(result.finalOutput);
    console.log(`\n[由 Agent "${result.lastAgent.name}" 回答]`);

    console.log('\n--- 完整 result 对象 ---');
    console.log(JSON.stringify(result, null, 2).slice(0, 5000));  // 截断防止过长
}

main().catch(console.error);