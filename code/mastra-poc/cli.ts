import 'dotenv/config';
import { mastra } from './src/mastra';

async function main() {
    const question = process.argv[2] || '我有哪些笔记?';
    console.log(`\n>>> 用户问: ${question}\n`);

    // 通过 mastra 实例拿到 agent
    const agent = mastra.getAgent('knowledgeAgent');

    // ⚠️ Mastra 用 generate(),不是 OpenAI SDK 的 run()/invoke()
    const result = await agent.generate(question, {
        maxSteps: 50,   // ← 加这个,允许多轮 ReAct
    });

    console.log('='.repeat(60));
    console.log('最终回答:');
    console.log('='.repeat(60));
    console.log(result.text);

    // 看完整结构(先用 JSON.stringify 探索)
    console.log('\n--- result 结构(前 3000 字符) ---');
    console.log(JSON.stringify(result, null, 2).slice(0, 3000));
}

main().catch(console.error);