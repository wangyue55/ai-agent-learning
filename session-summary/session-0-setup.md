---
date: 2026-05-11
type: reading-note
tags: [Agent, AI-learning, setup, TypeScript, Python, uv, pnpm]
project: ai-agent-learning
status: active
---

# Session 0: 工程化基础

> 阶段: 前置准备 | 时长: ~1h | 日期: 2026-05-11

---

## 🎯 本节目标(回顾)

让电脑能跑起两段"调用 DeepSeek API 的 Hello World"代码——一段 TypeScript,一段 Python。

- [x] TS 项目骨架可用
- [x] Python 项目骨架可用
- [x] .env 管理 API key 的习惯建立
- [x] Java → TS/Python 心智模型对照建立

---

## 💡 学到的核心概念

- **pnpm vs npm**:pnpm 用全局 store + 硬链接管理 `node_modules`,大幅节省磁盘和安装时间。v11 默认**阻止任何依赖的 install/postinstall 脚本**,需要 `pnpm approve-builds` 明确批准——这是供应链安全增强,反应了 npm 历史上多次供应链事件的教训。

- **uv 的革新**:Rust 写的现代 Python 工具,一站式管理 Python 版本 + 虚拟环境 + 依赖 + lockfile。`uv add` 自动建 venv 装包,`uv run` 自动激活 venv 执行命令。比 pip 快 10-100 倍。能管 Python 自身的版本是它最革新的地方——npm/pnpm 都做不到。

- **OpenAI 兼容请求结构**(后续所有 tool calling 的地基):
  - `client.chat.completions.create({ model, messages, tools? })`
  - `messages` 数组每条有 `role`:`system` / `user` / `assistant` / `tool`
  - 后面 Session 1 会加 `tools` (工具定义) 和 `tool_choice`

- **.env 标准做法**:`.env` 存真实 key,**必须** gitignore;`.env.example` 是模板,可提交,给协作者参考。商业项目 key 泄露到 git 是大事故。

- **base URL 切换是 "OpenAI 兼容" 的工程本质**:DeepSeek 改 `baseURL: 'https://api.deepseek.com'`,OpenAI SDK 其他代码不动就能直接用。这种"协议兼容"是大模型生态的重要约定。

- **Java → TS/Python 工程化映射表**:
  | 概念 | Java | TS | Python |
  |---|---|---|---|
  | 包管理 | Maven/Gradle | pnpm | uv |
  | 描述文件 | pom.xml | package.json | pyproject.toml |
  | 锁文件 | gradle.lockfile | pnpm-lock.yaml | uv.lock |
  | 依赖隔离 | 全局 Maven 仓库 | node_modules(项目本地) | 虚拟环境 |
  | 模块系统 | package + classpath | ESM (import/export) | import |
  | 类型 | 编译期强类型 | TS 编译期 + JS 运行时 | 默认动态,可加 type hints |

---

## 🔧 关键代码片段

### TS 端 hello-deepseek.ts

```typescript
import OpenAI from 'openai';
import 'dotenv/config';  // 副作用导入,触发 dotenv 读 .env

const client = new OpenAI({
  apiKey: process.env.DEEPSEEK_API_KEY,
  baseURL: process.env.DEEPSEEK_BASE_URL,  // 改 base URL 即可调 DeepSeek
});

async function main() {
  const response = await client.chat.completions.create({
    model: 'deepseek-chat',
    messages: [
      { role: 'system', content: 'You are a helpful assistant.' },
      { role: 'user', content: '用一句话介绍你自己,中文回答' },
    ],
  });
  console.log('Model:', response.choices[0].message.content);
}

main().catch(console.error);
```

### Python 端 hello_deepseek.py

```python
import os
from openai import OpenAI
from dotenv import load_dotenv

load_dotenv()  # 读 .env,等同 TS 的 import 'dotenv/config'

client = OpenAI(
    api_key=os.environ["DEEPSEEK_API_KEY"],
    base_url=os.environ["DEEPSEEK_BASE_URL"],
)

response = client.chat.completions.create(
    model="deepseek-chat",
    messages=[
        {"role": "system", "content": "You are a helpful assistant."},
        {"role": "user", "content": "用一句话介绍你自己,中文回答"},
    ],
)
print("Model:", response.choices[0].message.content)
```

### 项目命令速查(以后会反复用)

```bash
# === TS 项目 ===
pnpm init                              # 初始化 package.json
pnpm add openai dotenv                 # 加运行依赖
pnpm add -D typescript tsx @types/node # 加开发依赖(-D = devDependencies)
pnpm approve-builds                    # 批准被 block 的 build 脚本
pnpm hello                             # 跑(需在 package.json 的 scripts 加一条)

# === Python 项目 ===
uv init                          # 初始化项目
uv add openai python-dotenv      # 加依赖(自动建 venv)
uv run python hello_deepseek.py  # 跑(自动激活 venv)
```

### TS 与 Python 写法的关键差异

| 维度        | TS                             | Python               |
| --------- | ------------------------------ | -------------------- |
| 异步模型      | 必须 `async/await`               | 默认同步(也支持 asyncio)    |
| 打印        | `console.log`                  | `print`              |
| 字典/对象 key | 可不加引号                          | 必须加引号                |
| 读 .env    | 副作用导入 `import 'dotenv/config'` | 函数调用 `load_dotenv()` |

---

## 🚧 踩坑记录(复习时最有价值的部分)

### 坑 1: pnpm 11 默认阻止 esbuild 等依赖的 install 脚本

- **现象**: 装完依赖跑 `pnpm exec tsc --init` 报 `[ERR_PNPM_IGNORED_BUILDS] Ignored build scripts: esbuild@0.27.7`
- **原因**: pnpm 11 的安全增强——依赖在 install 阶段要跑 postinstall 脚本(常用于下载平台原生二进制),默认被屏蔽。防止恶意包通过 install script 注入
- **解决**: `pnpm approve-builds` 进入交互菜单,空格选中 esbuild,回车确认。pnpm 会在 package.json 自动写入:
  ```json
  "pnpm": { "onlyBuiltDependencies": ["esbuild"] }
  ```
  这是项目级白名单,以后 esbuild 不再被 block
- **Java 类比**: 像 Maven 在 build 阶段执行第三方 plugin 默认拒绝,要求 settings.xml whitelist
- **教训**: Node 生态比 Java 更警惕供应链。报错信息里 "Run xxx" 的提示要看完整

### 坑 2: tsc --init 不是必须的

- **现象**: `pnpm exec tsc --init` 因为坑 1 失败
- **解决**: 直接手动写 tsconfig.json 即可,`tsc --init` 只是生成默认模板供参考,不影响后续工作
- **教训**: 工具链报错时,先判断这一步是否绝对必要——很多"初始化"命令都只是便捷工具

### 坑 3: bash 误执行粘贴的程序输出

- **现象**: `bash-3.2$ Model: 我是一个...` 之后报 `bash: Model:: command not found`
- **原因**: 复制粘贴时把 Python stdout 又粘到了 shell prompt 后面。bash 把第一个空格前的词 `Model:` 当成命令名去 PATH 找
- **解决**: 无害,忽略
- **教训**: shell prompt 后任何输入都被尝试当命令执行。bash 是个"等下一行命令"的死循环,和 IDE console(只显示)完全不同

---

## 🤔 我的疑问 / 还想深挖的

(后续 session 不必专门处理,工作中遇到再深挖)

- ESM vs CommonJS 的具体差异和历史背景?为什么 `import 'dotenv/config'` 这种"副作用导入"是常见模式?
- pnpm 的硬链接机制具体怎么工作?为什么能跨项目共享 store?
- uv 是怎么管 Python 版本的?它下载的 Python 装在哪里?(`~/.local/share/uv/python/` 看一下就知道)

---

## 🆚 与已学内容的对比

(本节是起点,无对比内容)

---

## 📋 下一步预告

**Session 1: 手写 Agent loop 核心**

- **主题**: tool calling 协议 + ReAct 循环 + 消息状态管理
- **重点**: 不用任何框架,**亲手**敲 Agent loop 的核心代码(约 50-80 行)
- **协作模式**: Claude Code 仅能解释 / 调试 / 查 API,**禁止直接生成完整 loop 代码**(见 CLAUDE.md 第 7.1 节)
- **准备**: Session 1 开始时,在 `code/ts-baseline/` 下新建文件

---

## 相关文件

- [[CLAUDE]] — 学习项目总指令
- [[session-1-agent-loop]] — 下一节(占位,完成后回填)
- 代码产出:
  - `code/ts-baseline/hello-deepseek.ts`
  - `code/py-baseline/hello_deepseek.py`
