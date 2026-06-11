import { Agent, run, setTracingDisabled } from '@openai/agents';
import { listNotes, readNote, searchNotes, countWords, getCurrentTime, model } from './common';

setTracingDisabled(true);

// ===== 专家 1: Reader Agent =====
// 只负责"读笔记/列笔记"。工具集精简,职责单一。
const readerAgent = new Agent({
    name: 'Reader',
    handoffDescription: '专门处理读取笔记、列出笔记目录的请求',
    instructions: '你是知识库的阅读专员。负责列出笔记、读取笔记内容。不要向用户提及具体工具名称。',
    model,
    tools: [listNotes, readNote],
});

// ===== 专家 2: Analytics Agent =====
// 只负责"搜索、统计"。
const analyticsAgent = new Agent({
    name: 'Analytics',
    handoffDescription: '专门处理搜索笔记、字数统计等分析类请求',
    instructions: '你是知识库的分析专员。负责搜索笔记关键词、统计字数。可以先读笔记内容再统计。不要向用户提及具体工具名称。',
    model,
    tools: [searchNotes, readNote, countWords],  // 注意:搜索后可能要读再统计,所以 readNote 也给它
});

// ===== Triage Agent (分诊员) =====
// 不带业务工具,只判断"该交给谁"
const triageAgent = new Agent({
    name: 'Triage',
    instructions: `你是分诊员。根据用户问题判断该交给哪个专家:
- 想读笔记内容、想看笔记目录 → 转给 Reader
- 想搜索、统计字数 → 转给 Analytics
直接 handoff,不要自己回答业务问题。`,
    model,
    handoffs: [readerAgent, analyticsAgent],  // ← 这里声明"我可以 handoff 给谁"
});

async function main() {
    const question = process.argv[2] || '我有哪些笔记?';
    console.log(`\n>>> 用户问: ${question}\n`);

    // 从 triage 开始 run
    const result = await run(triageAgent, question);

    console.log('='.repeat(60));
    console.log('最终回答:');
    console.log('='.repeat(60));
    console.log(result.finalOutput);

    console.log(`\n[最终由 Agent "${result.lastAgent?.name ?? '?'}" 回答]`);
    console.log(`[共产生 ${result.newItems?.length ?? 0} 个 items]`);

    console.log('\n--- 执行轨迹 ---');
    for (const item of result.newItems ?? []) {
        // 每个 item 知道自己来自哪个 agent
        const agentName = (item as any).agent?.name ?? '?';
        console.log(`- [${item.type}] (agent: ${agentName})`);
    }
}

main().catch(console.error);    