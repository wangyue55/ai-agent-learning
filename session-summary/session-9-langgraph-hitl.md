---
date: 2026-05-21
type: reading-note
tags: [Agent, AI-learning, LangGraph, HITL, interrupt, Command, human-in-the-loop, production]
project: ai-agent-learning
status: active
---

# Session 9: LangGraph Human-in-the-Loop (HITL)

> 阶段: 第三阶段(深耕一个框架) | 时长: ~1.5h | 日期: 2026-05-21

---

## 🎯 本节目标(回顾)

给 Agent 加**安全阀**——在不可逆 / 高影响的动作前停下来等人审批。

- [x] 理解 HITL 三大场景(approve / review / edit)
- [x] 掌握 `interrupt()` + `Command(resume=...)` 两阶段机制
- [x] Demo 1: 简单 approve/reject
- [x] Demo 2: edit pattern(人修正 model 决策)
- [x] Demo 3: graph-level 审批节点(production 工具拦截器模式)
- [x] 深入: interrupt 的"无界延迟"问题与 TTL 机制

---

## 💡 核心概念(8 条)

### 1. HITL 是 production agent 的安全阀

Session 8 的断点续跑解决**意外失败**;HITL 解决**故意停下来等人**。

LangChain 文档原话: "An agent that deletes the wrong S3 bucket, commits a breaking change to main, or triggers a $2,000 API bill does not stop to ask for permission. It just acts."

问题不是 model 笨,是 **model 自作主张**——它的判断标准跟你不一样。

### 2. `interrupt()` + `Command(resume=...)` 两阶段机制

```python
from langgraph.types import interrupt, Command

# 阶段 1: 在节点/工具里调 interrupt() 暂停
decision = interrupt({
    "type": "approval",
    "action": "delete_note",
    "title": title,
    "message": "是否删除? 回复 approve / reject"
})
# graph 暂停, payload 存进 checkpoint

# 阶段 2: 调用方 resume
result = await app.ainvoke(Command(resume="approve"), config=config)
# graph 重启, interrupt() 函数返回 "approve"
```

三步:
1. `interrupt(payload)` 把 payload 存进 checkpoint,graph 暂停
2. 调用方拿到 `result["__interrupt__"]` 看到 payload,给人审批
3. 调用方 `ainvoke(Command(resume=value), config)` 继续,`interrupt()` 返回 value

### 3. HITL 硬依赖 checkpointer

LangChain 文档: "Without a checkpointer, the graph has no memory between the pause and the resume. LangGraph will raise an error at compile time if you try to use interrupt() on a graph without one."

**Session 8 是 Session 9 的前置**——没 checkpointer 就没 HITL。

### 4. ⚠️ 被 interrupt 的节点 resume 时从头重跑

LangGraph 官方: "It reruns any work in that node done before this is called, but no previous nodes."

被 interrupt 暂停的**那个节点**,resume 时**从节点开头重新执行**,只是这次 `interrupt()` 直接返回 resume 值不再暂停。**别的节点**(已跑完的)不重跑。

**生产意义**: interrupt **之前**的代码会重跑 → 要轻量、纯函数、无副作用。重量级 / 有副作用 / reasoning model 调用都放 interrupt **之后**。

**Java 类比**: 像 `synchronized` 块里遇到 `wait()` 暂停,`notify()` 唤醒后从 wait() 行继续。

### 5. 三大 HITL 场景

| 场景 | 含义 | Resume value 类型 |
|---|---|---|
| **approve/reject** | 二值审批 | string ("approve"/"reject") |
| **edit** | 人修正 model 的参数/内容 | 任意(string/dict) |
| **review** | 人审核 LLM 生成的内容再发布 | 结构化 dict |

Resume value 可以是任意类型——string / dict / list。

### 6. 两种 HITL 组织方式

| 方式 | interrupt 写在哪 | 工具代码 | 适合 |
|---|---|---|---|
| 工具内 interrupt(Demo 1/2) | 每个危险工具内部 | 含 HITL 逻辑(不纯净) | 少量危险工具 |
| graph-level 审批节点(Demo 3) | 一个统一的 approval 节点 | 纯净,只管业务 | **production,工具多** |

### 7. `Command(goto=...)` 是动态路由

```python
def approval_node(state) -> Command:
    decision = interrupt({...})
    if decision == "approve":
        return Command(goto="tools")           # 批准 → 执行
    else:
        return Command(goto="llm", update={"messages": reject_msgs})  # 拒绝 → 回 llm
```

approval 节点用 `Command(goto=...)` **自己决定下一步去哪**,不需要预先 `add_edge`。这是 LangGraph 比静态图更强的地方。

### 8. 只读工具不 HITL,写工具才 HITL

```python
DANGEROUS_TOOLS = {"delete_note", "update_note"}  # 集中管理

def route_after_llm(state) -> str:
    last_msg = state["messages"][-1]
    if not last_msg.tool_calls:
        return END
    has_dangerous = any(tc["name"] in DANGEROUS_TOOLS for tc in last_msg.tool_calls)
    return "approval" if has_dangerous else "tools"
```

**原则**: 只读工具(list/read/search)直接走 tools,危险工具(delete/update)走 approval。否则每次读笔记都要审批,agent 体验崩塌。

LangChain 文档: "Interrupt on irreversible, high-blast-radius actions only — not on every step."

---

## ⚠️ Production 注意点: interrupt 的"无界延迟"问题

### 问题本质: 有界执行 → 无界执行

正常 graph 几秒完成,执行时间可预测。interrupt 后执行时间**失去上界**——人可能 5 秒回来,也可能永远不 resume。

### 好消息: 挂起线程不占计算资源

LangGraph 文档: "interrupted threads don't take up any resources (beyond storage space)."

interrupt 的机制是 **state 存进 checkpoint,进程退出**。挂起的 thread:
- ❌ 不占 CPU / 内存 / DB 连接
- ✅ 只占存储空间(checkpoint 那几 KB)

### 坏消息: 四个真实危害

| 危害 | 说明 |
|---|---|
| **陈旧决策(最严重)** | 3 周前的"删数据库"决定,3 周后 approve 执行 —— 业务上下文已脱节,checkpoint 里的 state 跟当前现实不一致 |
| **存储膨胀** | 10 万个"发起但没审批"的僵尸 thread,checkpoint 表无限增长 |
| **用户体验黑洞** | 用户发起操作 → agent "卡住" → 不知道是 bug 还是等审批 → 流失 |
| **监控盲区** | 没 TTL 机制 = 运维看不见有多少 thread 卡了超过 24h |

### 解决方案: TTL 过期扫描(⚠️ LangGraph 不内置,应用层自己做)

LangGraph 文档: "Implement a TTL-based expiry job that scans for threads not resumed within a threshold (e.g., 24 hours) and marks them as abandoned."

三个组件:
1. **记录 interrupt 时间戳** —— interrupt payload 里带 `created_at`,或单独表/Redis 记录 `{thread_id: started_at}`
2. **定时扫描任务**(cron) —— 每小时扫描 interrupted thread,找"超过阈值还没 resume"的
3. **过期处理逻辑** —— 见下表

### 过期后的四种处理策略

| 策略 | 含义 | 适合场景 |
|---|---|---|
| **Fail-safe(默认拒绝)** | 超时 = reject | **危险操作** —— 拿不准就不做(绝大多数选这个) |
| Fail-open(默认批准) | 超时 = approve | ⚠️ 几乎不用,危险 |
| Escalate(升级) | 超时 = 转更高级审批人 | 重要但有备选审批人 |
| Notify + 保留 | 超时 = 通知但不自动决定 | 需明确人工决定 |

Fail-safe 实现: 扫描任务发现过期 thread 后,主动 `ainvoke(Command(resume="reject"), config)` 让 graph 走 reject 分支优雅结束,而不是永远挂着。

### TTL 该设多长 —— 取决于审批渠道

| 审批渠道 | 合理 TTL |
|---|---|
| Slack/钉钉点按钮(实时) | 几分钟 ~ 1 小时 |
| 邮件审批 | 1 ~ 2 天 |
| 法律/合规审批 | 几天 ~ 几周 |

### Java 类比

| LangGraph interrupt | Java 对应 |
|---|---|
| interrupt 等审批 | 分布式 Saga 某步等外部确认 |
| TTL 过期扫描 | 消息队列的 dead letter queue + TTL |
| 过期自动 reject | Saga 的补偿超时(compensation timeout) |
| interrupted thread 状态 | HTTP session timeout 的闲置过期 |

最贴切: **Saga 模式的补偿超时** —— 长事务卡在某步等待,必须有 timeout + 补偿动作。

---

## 🔧 关键代码

### Demo 1: 简单 approve/reject(工具内 interrupt)

```python
from langgraph.types import interrupt, Command

@tool
def delete_note(title: str) -> str:
    """删除指定笔记。⚠️ 不可恢复操作。"""
    decision = interrupt({
        "type": "approval",
        "action": "delete_note",
        "title": title,
        "message": f"是否删除笔记 '{title}'? 回复 approve 或 reject"
    })
    if decision == "approve":
        if title in notes:
            del notes[title]
            return f"✅ 已删除笔记 '{title}'"
        return f"⚠️ 笔记 '{title}' 不存在"
    else:
        return f"❌ 用户拒绝了删除 '{title}'"

# 调用方
result = await app.ainvoke({"messages": [...]}, config=config)
if result.get("__interrupt__"):
    iv = result["__interrupt__"][0].value
    # 展示 iv 给人审批...
    result = await app.ainvoke(Command(resume="approve"), config=config)
```

### Demo 2: edit pattern(人修正 model 参数)

```python
@tool
def update_note(title: str, new_content: str) -> str:
    """更新笔记内容(覆盖)。⚠️ 旧内容不可恢复。"""
    decision = interrupt({
        "type": "edit_review",
        "title": title,
        "proposed_content": new_content,
        "message": "回复 'approve' / 'reject' / 或直接给出修改后的内容"
    })
    if decision == "reject":
        return f"❌ 用户拒绝了更新 '{title}'"
    elif decision == "approve":
        notes[title] = new_content   # 用 model 提议的内容
        return f"✅ 已用 model 提议的内容更新 '{title}'"
    else:
        notes[title] = decision      # decision 是用户编辑的新内容
        return f"✅ 已用用户编辑后的内容更新 '{title}'"
```

### Demo 3: graph-level 审批节点(production 模式)

```python
DANGEROUS_TOOLS = {"delete_note", "update_note"}

def route_after_llm(state) -> str:
    last_msg = state["messages"][-1]
    if not last_msg.tool_calls:
        return END
    has_dangerous = any(tc["name"] in DANGEROUS_TOOLS for tc in last_msg.tool_calls)
    return "approval" if has_dangerous else "tools"

def approval_node(state) -> Command:
    last_msg = state["messages"][-1]
    tool_calls = last_msg.tool_calls
    decision = interrupt({
        "type": "batch_approval",
        "tool_calls": [{"name": tc["name"], "args": tc["args"]} for tc in tool_calls],
        "count": len(tool_calls),
    })
    if decision == "approve":
        return Command(goto="tools")
    else:
        # ⚠️ reject 时必须为每个 tool_call 注入 ToolMessage(API 硬约束)
        reject_msgs = [
            ToolMessage(
                content=f"❌ 用户拒绝执行 {tc['name']}({tc['args']})",
                tool_call_id=tc["id"],
                name=tc["name"],
            )
            for tc in tool_calls
        ]
        return Command(goto="llm", update={"messages": reject_msgs})

graph_builder.add_node("llm", call_llm)
graph_builder.add_node("approval", approval_node)
graph_builder.add_node("tools", ToolNode(tools))
graph_builder.add_edge(START, "llm")
graph_builder.add_conditional_edges(
    "llm", route_after_llm,
    {"approval": "approval", "tools": "tools", END: END}
)
graph_builder.add_edge("tools", "llm")
# 注意: approval 节点不需要 add_edge, 用 Command(goto=...) 自己决定去向
```

---

## 🌟 实测观察

### Demo 1/3 的 reject 行为一致

DeepSeek model 在 reject 后稳定表现为"**解释 + 询问是否重试**",不自作主张重删:
> "看起来删除操作被拒绝了。抱歉,我无法完成这个删除操作。你希望我再次尝试删除吗?"

**HITL 的设计目标达成**: 人审批不是惩罚 agent,是保持人的控制权。即使 model 想绕过,HITL gateway 仍然拦截危险工具。

### reasoning model 时代的交叉点

如果换 reasoning model(v4-pro),可能看到更"想办法绕过"的行为(Session 6 提到的"reasoning model 更自作主张")。但有了 HITL gateway,**即使 model 想绕过,危险工具仍被拦** —— 这就是 HITL 作为"安全阀"的价值。

注意: interrupt **之前**别放 reasoning model 调用 —— resume 时该节点从头重跑,reasoning 会重跑一遍,又烧一次 reasoning token。

---

## 🚧 踩坑记录

本节几乎没踩坑 —— Session 8 升级 Python 3.12 + LangGraph 1.1.10 后环境稳定。

唯一注意点(从 Session 8 延续):
- **reject 时必须为每个 tool_call 注入 ToolMessage** —— `AIMessage(tool_calls)` 后面必须跟对应 ToolMessage,否则 DeepSeek/OpenAI API 报错。Demo 3 的 reject 分支专门处理了这个。

---

## 🆚 第三阶段能力叠加(Session 7-9)

| Session | 能力 | 解决什么问题 | 底座 |
|---|---|---|---|
| 7 | 流式响应 | 用户体验(别让用户干等) | astream |
| 8 | 持久化 + 断点续跑 | 意外失败的恢复 | checkpointer |
| 9 | HITL | 故意停下等人(安全阀) | checkpointer |

**8 和 9 共享 checkpointer 底座**。Resume 机制是公共语言:
- Session 8: `ainvoke(None, config)` —— 从断点继续
- Session 9: `ainvoke(Command(resume=value), config)` —— 带决定继续

---

## 🆚 跟其他框架的 HITL 对比

| 能力 | LangGraph | OpenAI Agents SDK | Mastra | Pydantic AI |
|---|---|---|---|---|
| HITL 原生支持 | ✅ interrupt/Command | ✅ 部分 | ✅ tool approval | ✅ require_approval |
| 暂停后跨进程恢复 | ✅ checkpointer | 弱 | 看实现 | ✅ |
| 动态路由(approve/reject 不同走向) | ✅ Command(goto) | 弱 | 看实现 | 中 |
| 工程成熟度 | 高 | 中 | 中 | 中 |

LangGraph 的 HITL 是基于 checkpointer 的"一等公民"——其他框架多少都要"duct-taping"(拼凑)。

---

## 📋 下一步预告

**Session 10: LangGraph 可观测性(Observability)**

- 给 agent 加 tracing —— 看清每次运行的完整轨迹
- LangSmith(官方 SaaS)vs 自建日志 vs OpenTelemetry
- 关键 metrics: token 用量、每个工具耗时、reasoning token、错误率
- **reasoning model 时代的可观测重点**: 工具跳过监控(Session 5 发现的坑)
- 第三阶段还剩 1 节(Session 11 部署)后,进入第四阶段(源码分析)

---

## 相关文件

- [[CLAUDE]] — 学习项目总指令
- [[session-8-langgraph-persistence]] — 上一节(持久化与断点续跑)
- [[session-10-langgraph-observability]] — 下一节(占位)
- 代码产出:
  - `code/langgraph-poc/agent_hitl_basic.py`(Demo 1: approve/reject)
  - `code/langgraph-poc/agent_hitl_edit.py`(Demo 2: edit pattern)
  - `code/langgraph-poc/agent_hitl_gateway.py`(Demo 3: graph-level 审批节点)
