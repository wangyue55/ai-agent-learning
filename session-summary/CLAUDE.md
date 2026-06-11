# AI Agent 框架学习项目

> 本文件最初是学习项目的指令文件。**项目已于 2026-05-25 完成全部 14 个 session(四个阶段)。**
> 本文件现已升级为「指令 + 完整项目档案 + 第五阶段规划」三合一。
> Claude Code 在本目录工作时应首先阅读本文件。
> 项目状态：✅ 第一~四阶段完成 | 🟢 第五阶段进行中（C1-C5 完成，C6 待启动）
> 最后更新：2026-06-02

---

## 1. 项目目标

- 系统了解 AI Agent 应用开发框架生态（开源框架、大厂 SDK、产品级 Agent 应用）
- 建立可工作的 POC
- 为后续在工作中落地 Agent 方案做准备

**达成情况**：前两个目标已完成。第三个目标（工作落地）转入第五阶段（见第 14 节）。

## 2. 实战载体

**个人知识管理 Agent** —— 基于本人 Obsidian notebook，提供问答 / 总结 / 链接发现等能力。
该项目贯穿所有 session：每学一个新框架，就用它重写一次知识管理 Agent，便于横向对比设计哲学差异。

固定测试场景：5 个 mock 笔记 + 5 个工具（get_current_time / list_notes / read_note / search_notes / count_words）。基准任务："AI Agent 设计原则那篇笔记有多少字？"（答案 69 字）——这个任务贯穿全程，用于横向对比各框架。

## 3. 学习者背景

- Java 工程经验丰富
- TypeScript / Python 工程化经验缺失（这是 Session 0 存在的原因）
- React + TS 应用层熟悉，但对 Node 生态、Python 包管理、虚拟环境不熟
- 系统性探索 Claude Code 作为日常开发协作工具
- **真实工作场景**：B 端、金融领域，需考虑与存量系统对接、公司整体架构适配（第五阶段规划的关键输入）

## 4. 技术栈（实际使用版）

> ⚠️ 与最初计划有偏差，以下为 14 节实际使用的技术栈。

- **TypeScript**（第二阶段）：Node.js v22 + pnpm + tsx
- **Python**（第三、四阶段主线）：uv + pyproject.toml
  - **Python 3.12** —— Session 8 从 3.9 升级（3.9 不兼容 LangGraph 1.x 的 async/streaming）
- **大模型 API**：**全程 DeepSeek**（`api.deepseek.com`，OpenAI 兼容）
  - 与最初计划的"Anthropic Claude 为主"不同。原因：成本低 + OpenAI 兼容性好
  - 关键认知：「DeepSeek 全程单 model」使本项目架构上始终处于「绑定单 model」一端（详见 session-13）
- **第三阶段选定框架**：**LangGraph**（Session 6 决策——最稳定、最通用、Spring-DSL 式、契合 Java 背景）
- **关键库版本**（Session 8 后）：LangGraph 1.1.10、LangChain 1.2.18、langchain-deepseek 1.0.1
- **生产化组件**：FastAPI + uvicorn、PostgresSaver（psycopg + psycopg-pool）、Langfuse

## 5. 学习节奏

- 每个 session 目标 1 小时（实际：分析节准时，调试节常超时——见踩坑索引）
- 共 14 个 session，四个阶段，已全部完成

## 6. 完整路径（实际完成版）

### Session 0：工程化基础 ✅
TS 环境（Node + pnpm + tsconfig）、Python 环境（uv + pyproject）、API key 管理、Java vs TS/Python 工程差异。

### 第一阶段：手写 Agent（不用框架）✅
- **Session 1**：Agent loop 核心 —— tool calling 协议、ReAct 循环、消息状态
- **Session 2**：扩展 —— 多工具、错误处理、知识管理 Agent 雏形

### 第二阶段：横向对比框架（同一场景重写 4 次）✅
- **Session 3**：LangGraph —— 显式图/状态机派
- **Session 4**：OpenAI Agents SDK —— 最小原语派
- **Session 5**：Mastra —— TypeScript 原生工程化派
- **Session 6**：Pydantic AI 速览 + 四框架横向对比 → **决策：第三阶段深耕 LangGraph**

### 第三阶段：LangGraph 生产化深耕 ✅
- **Session 7**：流式响应（三层流式 / callback propagation）
- **Session 8**：持久化与断点续跑（Checkpointer / thread_id / time-travel）
- **Session 9**：Human-in-the-Loop（interrupt / Command / 5 层权限思想）
- **Session 10**：可观测性（callback / Langfuse / reasoning 监控）
- **Session 11**：部署（FastAPI / PostgresSaver / fallback 容错）

### 第四阶段：产品级 Agent 源码分析 ✅
- **Session 12**：Claude Code 架构分析（1.6%/98.4%、三大系统、cost-awareness）
- **Session 13**：OpenCode 源码分析（model-agnostic、Provider 层、约束决定架构）
- **Session 14**：多 Agent 架构（OpenClaw）+ 全项目收官
  - 注：Session 14 实际聚焦 OpenClaw 多 agent 架构。原计划的 Hermes Agent（"自学习派"）未深入，留作后续自选阅读。

### 第五阶段：工作中 POC 🔜
**规划已就绪，见第 14 节。** 不再是固定课程，改为「按工作实际需求拼装的模块」。

---

## 7. 协作准则（重要）

### 7.1 第一阶段（Session 1-2）的特殊规则 —— 已完成，存档备查
- ❌ 禁止直接生成完整 Agent loop 代码 / 一键生成业务代码
- ✅ 允许解释概念、调试错误、查询 API 用法
- ✅ 核心代码（约 50-80 行）必须由用户亲手敲

### 7.2 第二阶段及之后
- ✅ 可以更深度依赖 Claude Code 加速实现
- 但用户必须能解释"为什么这么写"，能口述每个框架的设计哲学

### 7.3 通用准则（第五阶段继续适用）
- 每个 session 严格控制在 1 小时内，超时则拆分
- **执行类任务（建目录、写代码、运行命令）必须先展示方案，等用户明确确认后才执行**
- 补充信息后需要明确确认方案才推进到下一步
- 不主动跑偏到当前 session 之外的话题
- 用 Java 思维类比 TS/Python 概念（本项目验证过：Java 类比对该用户非常有效）
- **代码必须配机制讲解**：第五阶段每段代码不只交付"能跑"，必须讲清它暴露/验证了什么底层机制——写代码是为了看见机制，不是目的本身。每个实验遵循"讲机制 → 写最小探针看见它 → 数据回扣 / 廉价驳假设"的闭环（C3 三节确立的范式）。这与 §7.1 第一阶段"亲手敲核心代码"呼应：第一阶段约束**动手**，第五阶段约束**懂原理**。

## 8. Session 总结生成规则

### 触发时机
- 每个 session 结束后，由用户主动要求"生成"
- 不在每个 session 自动生成

### 写入位置 / 命名
- `<notebook>/Projects/ai-agent-learning/SUMMARIES/`
- `session-N-<topic-slug>.md`

### 格式
- YAML frontmatter，符合 notebook-management skill 规范
- 标准区块：本节目标 / 核心概念 / 关键代码 / 踩坑记录（现象·原因·解决·教训）/ 下一步预告 / 相关文件
- 踩坑记录是本项目最有价值的资产，务必详尽

### 执行细节
- 写入后在 `## 相关文件` 用 `[[CLAUDE]]` 反向链接本文件
- 在前一个 session 总结追加 `[[session-N-xxx]]` 作为"下一步"指针，形成阅读链路

## 9. 项目目录结构（实际版）

```
<notebook>/Projects/ai-agent-learning/
├── CLAUDE.md                       # 本文件
├── SUMMARIES/                      # 15 个 session 总结（session-0 ~ session-14）
│   ├── _template.md
│   ├── session-0-setup.md
│   ├── ...
│   └── session-14-multi-agent-comparison.md
├── code/
│   ├── ts-baseline/                # 第一阶段：手写 Agent (TS)
│   ├── langgraph-poc/              # Session 3 + 整个第三阶段都在这里
│   │   ├── common.py               # 共享 model + 5 工具（model 用 ChatDeepSeek）
│   │   ├── agent_graph.py          # Session 3 baseline
│   │   ├── agent_streaming_basic.py / agent_streaming_advanced.py   # Session 7
│   │   ├── agent_memory_basic.py / _persistent.py / _recovery.py    # Session 8
│   │   ├── agent_hitl_basic.py / _edit.py / _gateway.py             # Session 9
│   │   ├── agent_observability.py / agent_obs_reasoning.py          # Session 10
│   │   ├── server.py / agent_fallback.py                           # Session 11
│   │   └── test_streaming.py                                       # 诊断脚本
│   ├── openai-agents-poc/          # Session 4
│   ├── mastra-poc/                 # Session 5
│   └── pydantic-ai-poc/            # Session 6
├── notes/                          # 临时笔记、草稿
└── （第四阶段无代码——源码分析，产出在 SUMMARIES）
```

## 10. Session 进度跟踪 —— ✅ 全部完成

- [x] **Session 0**：工程化基础
- [x] **Session 1**：Agent loop 核心
- [x] **Session 2**：Agent 扩展 + 知识管理 Agent 雏形
- [x] **Session 3**：LangGraph
- [x] **Session 4**：OpenAI Agents SDK
- [x] **Session 5**：Mastra
- [x] **Session 6**：Pydantic AI 速览 + 横向对比（→ 选定 LangGraph）
- [x] **Session 7**：流式响应 — 2026-05-11
- [x] **Session 8**：持久化与断点续跑 — 2026-05-19
- [x] **Session 9**：Human-in-the-Loop — 2026-05-21
- [x] **Session 10**：可观测性 — 2026-05-21
- [x] **Session 11**：部署 — 2026-05-25
- [x] **Session 12**：Claude Code 架构分析 — 2026-05-25
- [x] **Session 13**：OpenCode 源码分析 — 2026-05-25
- [x] **Session 14**：多 Agent 架构 + 全项目收官 — 2026-05-25

**14 / 14 ✅ —— 主项目完成。**

## 11. 重要参考资料

### 框架官方文档
- LangGraph: https://langchain-ai.github.io/langgraph/
- OpenAI Agents SDK / Claude Agent SDK / Mastra / Pydantic AI 官方文档

### 产品级 Agent 应用
- Claude Code（日常使用 + Session 12 架构分析）
- OpenCode: https://opencode.ai/
- OpenClaw: docs.openclaw.ai（注意安全 CVE，研究架构思路即可，不部署）
- VILA-Lab《Dive into Claude Code》：arXiv 2604.14228（Session 12/14 主要参考）

---

## 12. 真实踩坑索引（14 节积累，20+ 条）

> 这是本项目最值钱的资产。教程教"怎么做对"，这张表记录"做错时长什么样"。
> 格式：`现象 → 根因 → 解决`。

### 工程环境类
- **pnpm 装包后脚本不执行** → 新版 pnpm 默认不跑 build 脚本 → `pnpm approve-builds`
- **`pnpm tsx` 找不到** → tsx 要作为 dev 依赖装 → 确认 `pnpm add -D tsx`
- **Python 3.9 跑不通 LangGraph 1.x** → 3.9 不支持 contextvars auto-propagation + 新版库要 3.10+ → 升级 3.12（`rm -rf .venv && uv venv --python 3.12 && uv sync`）
- **`uv venv --force` 报错** → uv venv 无 --force 参数 → 先 `rm -rf .venv` 再建
- **LibreSSL warning** → macOS 自带 LibreSSL → Python 3.12 用 OpenSSL 后消失

### 框架 API 类
- **JSON Schema object 类型工具报错** → object 类型要写 properties → 补全 schema
- **tool_calls 为 null 时崩溃** → 模型可能不返回 tool_calls → 取值前判空
- **Mastra maxSteps 默认值低** → 默认步数不够多轮工具调用 → 显式调大 maxSteps
- **Mastra createTool v0→v1 API 变化** → 框架快速迭代 → 对照当前版本文档
- **LibSQLStore 报错** → 需要显式 id → 补 id 字段
- **Pydantic AI + DeepSeek 推理模型 tool_choice 不兼容** → Pydantic AI 用 output_type 时强制 tool_choice='required'，DeepSeek 推理模型不支持 → 换框架或换 model

### LangGraph 流式 / callback 类（Session 7）
- **同步 invoke() 在 node 里 buffer streaming** → 阻塞调用吞掉 token 事件 → node 改 `async def + await ainvoke()`
- **ChatOpenAI + base_url 接 DeepSeek streaming 受限** → ChatOpenAI 只保证官方 OpenAI 规格 → 用 `langchain-deepseek` 的 ChatDeepSeek
- **token 事件丢失（最隐蔽）** → node 不接收并传递 RunnableConfig，callback 链断 → `async def call_llm(state, config: RunnableConfig)` 且 `ainvoke(msgs, config)`
- **astream_events V2 在 Python 3.9 收不到 chat-model 事件** → 依赖 contextvars，3.9 不支持 → 用 `stream_mode=["updates","messages"]`
- **stream_mode messages 混入 ToolMessage** → 该模式 emit 所有 message 类型 → `isinstance(msg_chunk, AIMessageChunk)` 精确过滤

### LangGraph 持久化 / HITL 类（Session 8-9）
- **Resume 报"tool_calls must be followed by tool messages"** → 用新输入 invoke 会追加 message 破坏序列 → resume 用 `ainvoke(None, config)`
- **ToolNode 是原子节点** → 一组工具任一失败则整组不进 checkpoint → 工具级容错需把每个工具拆成独立节点
- **HITL reject 报 API 错误** → AIMessage(tool_calls) 后必须跟对应 ToolMessage → reject 时为每个 tool_call 注入拒绝 ToolMessage

### 可观测 / 部署类（Session 10-11）
- **Langfuse 环境变量读不到** → SDK 认 `LANGFUSE_HOST` 不是 `LANGFUSE_BASE_URL` → 改环境变量名
- **Langfuse SSL 握手超时** → 环境有代理，httpx 走代理失败（curl 直连却 200）→ `.env` 加 `NO_PROXY=us.cloud.langfuse.com`
- **observability 工具崩了把主程序带崩** → `auth_check()` 是硬调用 → Langfuse 初始化包 try/except，优雅降级
- **PostgresSaver setup 报 CREATE INDEX CONCURRENTLY 事务错误** → psycopg 默认非 autocommit → 连接池 `kwargs={"autocommit": True, "prepare_threshold": 0}`

### 认知修正类
- **reasoning model 跳过工具** → 最初以为是确定性规律（Session 5/6）→ Session 10 实测修正：是**概率性行为**，要看统计分布不能测一次下结论

### 第五阶段 Harness 内核类（C1-C5）
- **Kimi judge 三连配置拒绝** → "OpenAI 兼容"≠"OpenAI 一致"，temperature/thinking/tool_choice 三处锁 → `ChatMoonshot(temperature=0.6, thinking=False)`（坑 7, session-17）
- **judge 与人工分歧根因在 rubric 不在 judge** → judge 比人更字面，挖出 rubric 歧义 → rubric 拆开"换算日期"vs"安创建归属"（坑 8, session-17）
- **MCP 工具 sync invoke 撞 NotImplementedError** → MCP 协议本质 stdio 异步，无同步 transport，传染到 runner → 全链路 ainvoke + `asyncio.run`（坑 9, session-18）
- **common.py 顶层 side effect 被 server 子进程连坐** → import 即跑 load_dotenv + 建 model，子进程白建用不到的 client → 抽 `notebook_logic.py` 纯逻辑单一来源（坑 10, session-18）
- **流式聚合吞掉 vendor usage 字段** → `response_metadata.token_usage` 流式下为空，只剩 LangChain 归一化的 `usage_metadata` → cache 命中走 `usage_metadata.input_token_details.cache_read`（坑 12, session-19）
- **invoke 路径 usage 自带回来、.stream() 不** → 同一 model 两条执行路径 usage 契约不同 → 别照搬路径行为，每条 IO 路径各自验（坑 14, session-20）
- **TTL 默认值被供应商静默改、命中率无声归零** → Anthropic 2026-03 默认 TTL 1h→5m，没设 ttl 的代码全价重算 → 持续 log cache_read 当回归指标（坑 15, session-20）
- **专门 worker 蒙眼越界、全局约束被降级成概率遵守** → 禁用约束在任务全局，被隔离的 subagent 只收一句 task 看不见它 + 人设偏置招牌工具 → 全局约束(尤其合规红线)显式注入每一次 worker task / 收紧工具子集（坑 18, session-24；隔离对上下文卫生是优点、对全局约束传播是缺点）
- **单跑 verdict 会过度戏剧化** → DeepSeek 行为概率性，单跑只是一次采样，"multi 唯一负翻转"被 repeat=3 证伪(react 也 fail、plan 转头 fail 别的任务) → 关键判别任务 `repeat: 3`，quality 差先按分布读、落噪声里别当结构信号（方法学坑, session-24；S10"看分布别看单次"再次兑现）

---

## 13. 认知进化史 —— 14 节里"想法"是怎么长出来的

> 知识点会忘，但认知的进化轨迹值得留存。这是本项目真正的成果。

### 主线一："框架 vs LLM" —— 进化了 4 次
| 节点 | 理解 |
|---|---|
| S1 | "框架不让 model 更聪明" —— 框架好像没那么重要 |
| S5 | "但框架控制成本/延迟/可观测/控制力" —— 框架决定能不能用 |
| S12 | "98.4% 是基础设施" —— 框架就是那 98.4% |
| S12 思考题 | "**LLM 是一个人的智慧，agent 是管理一个/多个人完成项目**" —— 升华为「管理 vs 智能」 |

**终点结论**：Spring 不让 Java 更强，但让大型 Java 工程成为可能；agent 框架不让 LLM 更聪明，但让 LLM 完成复杂项目成为可能。**框架不改变智能，框架管理智能。**

### 主线二："production 化的工作量在哪"
S5「框架控制成本/延迟」→ S11「production 化 80% 在基础设施」→ S12「Claude Code 98.4% 是确定性基础设施，agent loop 只占 1.6%」。

### 主线三："怎么做技术选择"
S6「框架选型 = 匹配需求，不追流行」→ S13「约束决定架构——没有最好，只有最适合给定约束」→ S14「多 agent 不是更高级，是单 agent 撞墙后的解法」。

### 三句半带走的话（项目收官提炼）
1. agent = llm use tool in a loop（是什么）
2. production 是 80% 围绕 agent 的框架（怎么做）
3. 设计 agent 一定要关注 cost-awareness（核心约束）
   + （半句）agent = 管理一个/多个人完成复杂项目的工程

### 能力地图（诚实版）
- ✅ **已掌握**：agent 原理、4 框架选型、production 基础设施 MVP（流式/持久化/HITL/可观测/部署——用 production 同款 API，差规模）、源码阅读与架构对照分析
- ⚠️ **懂概念未实操**：compaction、多层权限、多 agent
- ⚠️ **知道存在没碰过**：eval 闭环（dataset + 回归测试 + LLM-as-judge）→ **已选定为第五阶段第一步**

---

## 14. 第五阶段规划：瞄准 DeepSeek Harness 研发岗 🎯

> 第四阶段结束后，明确了下一步目标：**瞄准 DeepSeek「Agent Harness 研发工程师」岗位**。
> 第五阶段不再是"系统了解 agent 生态"，而是"把 14 节的系统了解，升级成 JD 要求的『第一手实践』，并补齐缺口"。
> 目标确定日期：2026-05-25

### 14.1 为什么是 Harness 研发岗

参考三份 DeepSeek Harness 团队 JD（研发 / 全栈 / 产品，均 2026-05-22 发布）：

- **研发岗**核心要求 = Agent 机制的深度理解 + 对模型行为有判断 + 高强度用 agent 产品 —— 正是本项目 14 节做的事
- 不要求 Rust/K8s（全栈岗），不要求 UI/UX + 系统性数据方法（产品岗）
- 与学习者 Java 工程底子 + 14 节 agent 实操 + 踩坑索引衔接最短
- JD 加分项明确写"个人开源作品及开源社区的深度贡献" → 给出清晰产出目标

**核心概念对齐**："Model + Harness = Agent，除模型外所有工作都属于 Harness" —— 这跟 Session 12 学的"Claude Code 1.6% 是 AI 逻辑 / 98.4% 是基础设施"是同一件事。**Harness ≈ 那 98.4%**。本项目第三阶段（生产化）本质就是 Harness Engineering，只是当时没用这个词。

### 14.2 JD 能力对照（研发岗硬性要求 vs 现状）

| JD 要求 | 现状 | 缺口 |
|---|---|---|
| LLM API | ✅ 全程用 DeepSeek API | — |
| Agent Loop | ✅ Session 1 手写 | — |
| Tool Use | ✅ Session 2-5 反复实现 | — |
| Reasoning | ✅ Session 5/6/10 深入 + 修正认知 | — |
| Memory | ✅ Session 8 + 概念辨析 | — |
| Context Engineering | ✅ C3 机制层(window/cache/rot)系统化 | 工程层(编排)留 C6 |
| Harness Engineering | ✅ 整个第三阶段就是 | 需"正名"+补全 |
| Prompt Engineering | ⚠️ 一直在用，没系统化 | 系统化 |
| Multi-Agent / Subagent | ✅ C5 完成(session-24/25)，Supervisor 真隔离 + 隔离探针(收益侧 token 经济学) | 已补完 |
| KV Cache | ✅ C3 系统理解机制 + 探针实测 | — |
| MCP | ✅ C2 实操(stdio server + adapter) | — |
| Skills | ✅ C4-2 完成(session-23)，作为可迁移 context-engineering 模式系统化 | — |
| Planning | ✅ C4-1 完成(session-22)，Plan-Execute 探针对照纯 ReAct | — |

**结论**：核心能力已全部覆盖。~~MCP~~（C2）、~~KV Cache + Context~~（C3）、~~Skills~~、~~Planning~~（C4）、~~多 agent/subagent~~（C5）逐一补完。定位是"核心已具备，系统化已有 + 做开源作品"，剩 C6（三大 Engineering 系统化）收口。

### 14.3 第五阶段路径：公共内核 C1-C6 + 研发岗分支

> 设计原则：先夯实三份 JD 共同要求的"公共内核"，再走研发岗分支。
> 仍遵守第 7 节协作准则：每模块约 1 小时拆分、执行前先确认方案、Java 类比。

#### 阶段一：Harness 公共内核（C1-C6）

| 模块 | 内容 | 对应 JD 关键词 | 缺口 |
|---|---|---|---|
| **C1 · eval 闭环** | 给知识管理 agent 建 eval：10-20 真实任务 dataset + 成功标准 + 回归对比。跑顺后上 LLM-as-judge | Context Eng. / 数据方法 | ✅ 已完成(session 15-17) |
| **C2 · MCP 实操** | 给 agent 接一个 MCP server，亲手体感（把"读笔记"做成 MCP 工具，Claude Code 本身支持 MCP） | MCP | ✅ 已完成(session 18) |
| **C3 · KV Cache + Context 机制** | 系统理解 KV Cache、prompt caching、context window —— "对模型行为有判断"的根基 | KV Cache / Context Eng. | ✅ 已完成(session 19-21) |
| **C4 · Skills + Planning** | 补两个没碰过的概念：Claude Code 的 Skills 机制、planning 作为独立模块 | Skills / Planning | ✅ 已完成(session 22-23) |
| **C5 · 多 agent / Subagent 实操** | 用 LangGraph 做一个真多 agent demo（已懂概念，缺手感） | Multi-Agent / Subagent | ✅ 完成(session-24/25) |
| **C6 · 三大 Engineering 系统化** | Prompt / Context / Harness Engineering 各系统过一遍，给第三阶段的实践"正名"+补全 | 三大 Engineering | 部分已有 |

**阶段一顺序**：C1 → C2 → C3 → C4 → C5 → C6
理由：eval 是"元能力"——没有标尺，后面任何模块都只是"我觉得变好了"。先有尺，再加功能。

#### 阶段二：研发岗分支

- **继续读源码**：用 Session 12-14 的方法，读更多 harness 实现（Claude Code / OpenCode / 其他）
- **工程深度**：agent 系统的可靠性、可扩展性（呼应 JD"推动 Agent 系统的可靠性与可扩展性"）
- **⭐ 开源作品**：做一个有完成度的开源 agent 项目 —— JD 加分项明确点名"个人开源作品及开源社区的深度贡献"。这是研发岗最有力的敲门砖。建议方向：把知识管理 agent 打磨成一个可发布的开源项目，或基于 C1-C6 的某个模块做一个独立工具

### 14.4 第五阶段执行说明

- 总结仍按第 8 节规则生成，命名 `session-15-xxx.md` 起（C1 = session-15，以此类推）
- 每个模块结束时由 Claude Code 协助 review 并更新本文件第 14 节进度
- 建议每个新模块**新开一个对话**，给出新开对话的提示词和需要提供的文件列表，开头让 Claude Code 先读本 CLAUDE.md 作为存档点
- 新对话的执行模式：讨论 → 你给方案 → 我确认 → 我动手 → 贴结果 → 你深化

### 14.5 第五阶段进度跟踪

- [x] **C1 · eval 闭环**
- [x] **C2 · MCP 实操**
- [x] **C3 · KV Cache + Context 机制**
- [x] **C4 · Skills + Planning**
  - [x] **C4-1 · Planning**（session-22）
  - [x] **C4-2 · Skills**（session-23）
- [x] **C5 · 多 agent / Subagent 实操**
  - [x] **C5-1 · Supervisor 真隔离**（session-24）
  - [x] **C5-2 · 隔离探针 + 拓扑深化 + HermesAgent 拔高**（session-25）
- [x] **C6 · 三大 Engineering 系统化**
- [ ] **分支 · 开源作品**（贯穿阶段二）

---

## 15. 给下一阶段的自己 —— 三条提醒

1. **先把 eval 做出来，再学新东西。** 没有标尺，compaction、多 agent 都会变成"我觉得变好了"。从"10 个任务 + 人工对比"起步，别等"完美的 eval 系统"——那又是堆砌。

2. **坑还会再踩，这正常。** 14 节踩了 20+ 个坑，以后只多不少。区别是现在 debug 有方法了：看报错的真实位置、做最小复现、隔离变量。第 12 节踩坑索引会一直增长——它增长的速度，就是成长的速度。

3. **保持"先质疑需不需要"的本能。** 这是整个项目最宝贵的产出。瞄准 Harness 岗后更要记住：JD 要的是"对模型行为有品味有判断力"——判断力不是背知识点背出来的，是大量实操 + eval 积累的。所以 C1（eval）排第一不只是学习顺序，是这个岗位能力的根。

---

## 16. 里程碑记录

- **2026-05-25** 第一~四阶段（14 节）全部完成。四阶段：基础 / 框架对比 / 生产化 / 源码分析。
- **2026-05-25** 明确下一步目标：DeepSeek Agent Harness 研发工程师岗。第五阶段重新规划为"公共内核 C1-C6 + 研发岗分支"。
- **2026-05-28** C1（eval 闭环）完成，session 15-17：dataset+runner+baseline / 回归 diff+噪声地板 / LLM-as-judge。完整的尺就位。
- **2026-05-29** C2（MCP 实操）完成 session 18（eval-as-instrument 首次跑通）；C3（KV Cache + Context 机制）完成 session 19-21（KV cache / prompt caching / context window 机制 + 探针实测）。
- **2026-06-01** C4-1（Planning）完成 session-22：Plan-and-Execute 探针对照纯 ReAct。核心发现——本任务套上 planning 价值恒零、成本随复杂度上升（执行器越界 + 跨步上下文断裂，留 C6）；ReAct/Plan-Execute 两模式归位 + 其他设计模式拔高。
- **2026-06-01** C4-2（Skills）完成 session-23 + C4 收官：渐进披露自建探针，实测"渐进披露是更缓线性非平、省幅由 desc:body 比值定"；skill 可靠传约定但子规则受 model 能力限；Claude/HermesAgent 加载机制对照坐实可迁移定位。留 C5（agent 自创 skill 闭环）/ C6（第三层脚本 + 描述层检索）接口。
- **2026-06-02** C5-1（多 agent / Subagent）完成 session-24：手搓 Supervisor 真隔离探针（supervisor + searcher/reader_counter，独立 context + 工具子集 + 结果只回产物），三方对照单 ReAct/plan-execute。核心发现——quality 差落在模型噪声里（三方都抖），但成本差稳定单向（multi 2.78× ReAct 调用、cache 最低 0.74）；隔离把全局约束降级成"概率性遵守"（坑 18，对金融合规有用）；拆解粒度概率性且支配成本；隔离的 cache 代价接 C3、给 C5-2 HermesAgent 埋靶。方法学：单跑"唯一负翻转"被 repeat=3 证伪，S10"看分布"再兑现。
- **2026-06-02** C5-2（隔离探针 + 拓扑深化 + HermesAgent）完成 session-25，**C5 收口**：standalone 隔离探针量"收益侧"——supervisor 看压缩报告 vs 完整轨迹的 context token。核心发现——隔离不是 O(1) 而是"更缓的线性"，边际省 **3.2x**、累计省 ~2.1x(O(N²) 量级)，且收益随 worker 数放大(ratio 1.27→2.46)；收益形状与 C4-2 渐进披露同形(report:trajectory ≈ desc:body)，同一条 context 压缩原理第三次现身(C3/C4-2/C5-2)。把 C5"收益与代价同源"钉成两个数(代价=cache 0.74 / 收益=省 3.2x)。讲解：network/hierarchical 结合金融(supervisor 首选、network 慎用难审计、hierarchical 够大才上且合规可自成团队)、HermesAgent 自创 skill(JIT 编译类比，治 Finding 4 cache 病灶的落地修法：人设进前缀/task 进后缀；金融降级为提议+人审)。
- 🔜 下一步：C6（三大 Engineering 系统化），于启动时新开对话

---

> 本文件随项目进展更新。第一~四阶段已封存归档；第五阶段每个模块结束时由 Claude Code 协助 review 并更新。
> —— 一段旅程的完整记录。下一站：补齐缺口，做出开源作品，对线 Harness 研发岗。
