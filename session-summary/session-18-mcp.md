---
date: 2026-05-29
type: retrospective
tags: [Agent, AI, MCP, DeepSeek, LangGraph, Eval]
project: ai-agent-learning
status: active
---

# Session 18 · C2 · MCP 实操(尺第一次量 harness 改动)

第五阶段 C2 模块。工具从进程内函数 → MCP stdio server,**第一次用 C1 的尺当回归仪器测一次真实 harness 改动**。结果干净:零功能信号,且过程中数据驳掉了我一个机制性假设——这正是尺该干的活。

## 本节目标

1. 把 common.py 里 5 个工具抽成 MCP stdio server,agent 当 client 接回来。
2. **守单一变量纪律**:agent_mcp 和 agent_graph 严格只差"工具来源",其余结构/变量名/prompt 一字不动。
3. **用 C1 的尺量 harness 改动**:verdict 翻转 / 行为漂移分层判读,完成 C2 模块。

## 关键设计决策

### 1. 单一变量纪律 = C2 唯一能成立的前提

如果 agent_mcp 顺手"优化"了图、调了 prompt、改了任何参数,eval diff 测出的差异就不归 MCP 这一变量了。Java 类比:A/B 测试只该有一个 B。这条纪律落地后,Step 2 的 diff 才能干净归因。

### 2. 抽 notebook_logic.py:不是为了重构,是为了躲一颗雷

server 是 client 子进程拉起的。如果 server `import common`,会**连坐执行 common 顶层的 `load_dotenv()` + `ChatDeepSeek(...)`**——子进程白建一个用不到的 model,且要求 `DEEPSEEK_API_KEY` 在子进程 env 里能读到。抽 `notebook_logic.py`(纯逻辑,零重型依赖)是同时满足"复用 / 单一来源 / 子进程干净 import"的唯一解。common.py 的公开接口(`model` / `tools` / 单工具 / `notes`)未变,现有 agent 脚本零影响。

### 3. server 协议层先单独 smoke,不通过 LangChain 这层

`smoke_test_mcp_server.py` 用官方 `mcp` SDK 直连 stdio,16 条断言覆盖:连接 / 工具发现 / 描述漂移哨兵 / happy path / error path / 端到端基准任务复现。**故意不走 `langchain-mcp-adapters`**,把"server 协议层"和"adapter/agent 接得对不对"隔成两层——server 关过了再去接 agent,出问题定位面减半。

### 4. 分两步测,async runner 和 MCP 接入分离归因

Step 1 必须先做,因为 MCP 强制整条链路 async(见坑 9),runner 也得迁。这次 runner 改动按理对 sync 图行为透明,**但"按理"和"测过了"在 C1-2 噪声地板那节已经划清过界**。先用 async runner 跑老 agent_graph 和 5-28 sync baseline 对一次,把 "async 改动透明" 钉死成事实,再去测 MCP 的纯效应。

## 关键代码

### 文件布局

```
notebook_logic.py         (新) notes + 5 段纯逻辑, 单一来源
notebook_mcp_server.py    (新) FastMCP, 5 工具 delegate 到 notebook_logic
agent_mcp.py              (新) 与 agent_graph 一字不差, 除 Step 0 异步拉 tools
common.py                 (改) @tool 函数体改 delegate, docstring 一字未动
run_eval.py               (改) async 迁移 + AGENT_MODULE 环境变量开关
smoke_test_mcp_server.py  (新) 16 条协议层断言
```

### agent_mcp 的"一字不差"

```python
# 与 agent_graph.py 唯一的差别: Step 0
_client = MultiServerMCPClient({
    "notebook": {
        "command": sys.executable,
        "args": [str(SERVER_PATH)],
        "transport": "stdio",
    }
})

async def _load_tools():
    return await _client.get_tools()

tools = asyncio.run(_load_tools())  # 模块 import 时一次性拿到, 从此 app 调用全程同步表层
# 从这往下 Step 1-4 与 agent_graph.py 字面相同
```

### runner 切换:环境变量,不复制脚本

```python
AGENT_MODULE = os.environ.get("AGENT_MODULE", "agent_graph")
app = importlib.import_module(AGENT_MODULE).app
# 输出文件名按 agent 加 tag, 避免覆盖既有 baseline
tag = "" if AGENT_MODULE == "agent_graph" else f"-{AGENT_MODULE.replace('agent_', '')}"
```

复制一份 `run_eval_mcp.py` 是反向解——违反单一来源,改了原 runner 还得同步 patch 副本。

## 结果

### smoke test:16/16 PASS

server 协议层稳。5 工具齐、名字无前缀、描述哨兵全过,happy 5 条 + error 3 条 + 端到端(`read_note → count_words = "69"`)全过。

### Step 1 · async runner 透明性(agent_graph 在 sync vs async runner 下)

```
verdict 翻转: 0 个    ← async 迁移对同步图 verdict 透明, 前提钉死
行为漂移:    2 个    T4-01, T4-02 (C1-2 噪声地板已知抖动集成员)
完全稳定:    12 个
```

### Step 2 · MCP 纯效应(in-process async vs MCP async,只差工具来源)

```
verdict 翻转: 0 个    ← MCP 接入 verdict 透明
行为漂移:    4 个    T2-02, T3-02, T4-01, T4-02
完全稳定:    10 个
```

### Step 3 · manual 任务跨 judge 比对

T3-03、T4-02 在两份 baseline 上**都 judge=pass**,Kimi 判词理由各自扣 rubric、相互独立产出——MCP 这层没让 manual 任务的判定漂移。

### Finding(头条)· MCP 这次 harness 改动 verdict + trajectory 双层透明

开测前我埋的预期是:**可能 verdict 透明但 trajectory 漂移**(描述序列化策略不同)。数据驳了这个预期——见 Finding 2。

### Finding 2 · 描述漂移假设被 30 秒验证打死

Step 2 的 4 条 trajectory 漂移分两堆:
- A 堆(T4-01, T4-02):Step 1 同位置也漂,**C1-2 噪声地板已划界的成员**。
- B 堆(T2-02, T3-02):只在 Step 2 出现,**两条都表现为"少用 / 不用 search_notes"**——方向一致,机制性怀疑指向 FastMCP 把整段 docstring(含 `Args:`)塞给 model,而 LangChain `@tool` 可能解析 Google 风格只留主描述。

30 秒验证(`print(repr(tool.description))` 字符级对比):

```
read_note:
A (common.@tool): '...笔记标题'
B (via MCP):     '...笔记标题\n    '   ← 仅多 5 字符尾随空白
```

**两边描述实质一致**——LangChain `@tool` 并不拆 Args 段(这是意外发现),FastMCP 字面照搬 docstring 含源码缩进。5 字符尾随空白不可能解释工具选择漂移。假设被打死,**B 堆也归回噪声**——单样本运气在等价路径上抖动,Step 1 那次刚好两端同条,Step 2 这次落不同条。

### Finding 3 · "信号是没信号"——尺的另一种成功

C2 测出来"MCP 这次 harness 改动对 agent 行为零功能影响",这是**阴性结论且是有价值的阴性结论**。Java 类比:一个 refactor 后所有现有测试仍 pass,不意味着白测——它意味着重构没破坏契约,这就是测试存在的理由。

## 踩坑记录

### 坑 9 · MCP 工具异步纯净,sync invoke 撞 NotImplementedError

- **现象**:第一版 agent_mcp 写成同步,`app.invoke()` 跑到 ToolNode 抛 `StructuredTool does not support sync invocation`。
- **根因**:MCP 协议本质 stdio 异步消息往返,**没有同步 transport 路径**。`MultiServerMCPClient.get_tools()` 返回的 StructuredTool 只实现 `_arun`,`_run` 留 NotImplementedError。任何碰到 MCP 工具的执行链路必须 end-to-end async——这是 IO surface 强加的结构性约束。
- **传染性**:不止 agent 自己,**runner 也得迁**。`app.invoke` 在 ToolNode 那一刻就会同样炸。这次 agent 修完直接拿 runner 试 MCP,撞第二次。
- **解决**:agent_mcp + run_eval 全链路改 ainvoke + `asyncio.run(main())`。`app.ainvoke` 对 sync 节点图也兼容(Step 1 已证),所以 runner 这次迁移对 agent_graph 透明。
- **教训**:**新接入的 IO 边界必须重新 smoke 一遍同步/异步契约,不能照搬之前的执行模型**。与坑 7("OpenAI 兼容" ≠ "OpenAI 一致")同根:协议层的"兼容"是表面的,底下还有 transport 异步性、参数锁、描述序列化等暗礁,每次都得重测。

### 坑 10 · common.py 顶层 side effect 会被 server 子进程连坐

- **现象**:第一版打算 server 直接 `from common import notes, read_note` 复用现有逻辑。
- **根因**:common.py 顶层有 `load_dotenv()` 和 `model = ChatDeepSeek(...)`。一旦 server 子进程 import common,这两行会执行——子进程**白建一个用不到的 DeepSeek 客户端**,且要求 `DEEPSEEK_API_KEY` 必须在子进程 env 里读到(stdio 子进程的 env 继承是另一条暗礁)。
- **解决**:抽 `notebook_logic.py`(notes + 5 段纯逻辑,零重型依赖),common 和 server 都 import 它。common 的公开接口不变,现有 agent 脚本零影响。
- **教训**:**模块顶层 side effect 是"谁 import 谁付钱"**。一个共享模块的 import 成本会被它所有消费者承担——包括将来的子进程消费者,这种远距离耦合不抽不容易发现。和坑 6"脚本放哪由它 import 什么决定"同向但更深一层。

### 坑 11(轻)· FastMCP 字面照搬 docstring 含源码缩进

- **现象**:描述字符级对比时,B 比 A 多 `\n    `(换行 + 4 空格)。
- **根因**:FastMCP 把 docstring 原文塞进 description,包括 `Args:` 块后到闭合 `"""` 前的源码缩进。LangChain `@tool` 做了 rstrip。
- **影响**:无——5 字符尾随空白对 model 选择不构成信号。
- **教训**:**MCP 这层是字面字符串通道,谨慎假设它会做任何"清理"**。真要追求字符级一致,server 端可以显式 `.strip()` docstring,但不值得为这种无害的差异动手——记下作为已知怪癖更划算。

## 认知修正

### 修正 1 · "MCP 接入可能 verdict 透明而 trajectory 漂移"——预设被自己的尺驳掉

开测前我的预设是:**描述序列化策略不对称**(FastMCP 不拆 Args,LangChain 拆)会导致 trajectory 层有可测信号。30 秒字符级对比把这个机制性假设打死——LangChain `@tool` 也不拆 Args。**这次 MCP 改动 verdict + trajectory 双层透明**,B 堆漂移是噪声不是 MCP 因果。

这条修正的元价值高于内容本身:**尺让"被错"变得廉价**——有具体假设 → 廉价验证 → 数据驳了 → 反向更新解释。session-15 把这条作为开篇承诺(把模糊感受变成可观测的数),C2 是它第一次在 harness 改动上兑现。

### 修正 2 · "Harness 改动有粒度"作为一般性提醒仍成立,但本次实测没支持

verdict 透明 ≠ trajectory 透明,这条作为思维框架是对的——`compare_baselines.py` 同时报这两层就是为此服务。但**这次 MCP 接入两层都透明**,不能拿 C2 的数据当这条认知的实证。需要等未来某个真有 trajectory 信号的 harness 改动来支持。

### 修正 3 · LangChain `@tool` 没我以为的那么聪明

意外发现:LangChain `@tool` 的 `description` 字面包含整段 docstring(含 `Args:` 段),并未做 Google 风格解析把 Args 拆到 args_schema 描述里。**这条直接影响 prompt-as-tool-description 的设计预期**——如果用 docstring 做 in-band 工具说明,Args 段会进 model 视野,要意识到这一点。

## 局限

1. **单样本噪声没真正定性 B 堆**。T2-02、T3-02 trajectory 漂移究竟是纯噪声还是有 MCP 特有偏差,需要这两条 task 都 repeat=N 跑分布才能严格判。两端 verdict 都 pass,本次不值这个 API 钱,但严格说"归回噪声"是基于"描述实质一致 → 没机制性解释 → 默认噪声"的合理推断,不是分布实证。
2. **只测了 stdio transport**。HTTP/SSE transport 的描述序列化、参数锁、async 契约是否一致,完全未知。下次接 streamable-http 时要重 smoke 一遍。
3. **没量性能**。stdio 子进程每次工具调用的 RTT 没测,基准任务跑下来体感比进程内慢,但没数。dataset 长大或加 latency budget 后这条变重要。
4. **Claude Code 当 MCP consumer 没接**。原方案的 stretch goal——用 `.mcp.json` 把同一个 server 接进 Claude Code,体感另一种 client。这次没做,要做需要 C2-b。
5. **描述字符级一致 ≠ 未来一致**。这次 5 个工具 docstring 都很简单,FastMCP 和 LangChain `@tool` 序列化策略碰巧落到同结果。docstring 复杂起来(多段、嵌套示例、特殊字符)可能漂得更多。

## C2 模块小结

C1 把仪器造好,C2 第一次把它当回归仪器用。**eval-as-instrument 模式跑通**:有具体改动 → 设计单一变量比对 → 跑 → 读层级 diff → 廉价驳假设 / 钉信号。后续 C3-C6 任何改动按这套打。

贯穿纪律的又一次兑现:**单一变量**(agent_mcp 严格只差工具来源 + 分两步剥离 async 变量)、**validate-first**(smoke test 16 条断言、描述哨兵、字符级 30 秒验证)、**ground truth 单一来源**(notebook_logic 同时供 common 和 server,runner 不复制副本)、**抵制功能蔓延**(用环境变量切换 agent 而非复制 runner,描述差异不动手"清理")。

## 下一步:C3

C1 把仪器造好,C2 用仪器量了一次 harness 改动。下一节进 C3——届时把 CLAUDE.md 对应章节贴出,对齐 plan。

## 相关文件

- [[CLAUDE]] — 项目档案 + 第五阶段规划
- [[session-15-eval-loop]] — C1-1
- [[session-16-regression-noise-floor]] — C1-2
- [[session-17-llm-judge]] — C1-3
- `code/langgraph-poc/notebook_logic.py` — 本节产出(纯逻辑单一来源)
- `code/langgraph-poc/notebook_mcp_server.py` — FastMCP stdio server
- `code/langgraph-poc/agent_mcp.py` — MCP 版 agent(与 agent_graph 严格只差工具来源)
- `code/langgraph-poc/smoke_test_mcp_server.py` — 16 条协议层断言
- `code/langgraph-poc/common.py` — 改 delegate,公开接口不变
- `code/langgraph-poc/run_eval.py` — async 迁移 + AGENT_MODULE 切换
- `code/langgraph-poc/eval/results/baseline-2026-05-29.json` — async runner + agent_graph
- `code/langgraph-poc/eval/results/baseline-mcp-2026-05-29.json` — async runner + agent_mcp
- `code/langgraph-poc/eval/results/baseline-2026-05-29-judged.json` / `baseline-mcp-2026-05-29-judged.json` — judge 后
- [[session-19-kv-cache]]
