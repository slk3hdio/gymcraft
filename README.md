<p align="center">
  <img src="src/main/resources/gymcraft.png" width="160" alt="GymCraft 图标">
</p>

# GymCraft

GymCraft 是面向 Minecraft / NeoForge 的强化学习环境模组。它把游戏中的 Mob 与
`PlayerSimEntity` 包装成 Gymnasium 风格环境，外部 Python Agent 通过 gRPC 调用
`reset()` 和 `step()`，也可以直接运行随 Python 包安装的训练与 LLM demo。

[介绍视频](https://www.bilibili.com/video/BV1yhax6fEKB/?spm_id_from=333.1387.homepage.video_card.click&vd_source=895925a189f9deccec4ac27b2c17591f)

<p align="center">
  <a href="https://github.com/slk3hdio/gymcraft/releases/latest"><img src="https://img.shields.io/github/v/release/slk3hdio/gymcraft" alt="GitHub Release"></a>
  <a href="https://pypi.org/project/gymcraft/"><img src="https://img.shields.io/pypi/v/gymcraft" alt="PyPI"></a>
  <img src="https://img.shields.io/badge/Minecraft-26.1.2-brightgreen" alt="Minecraft 26.1.2">
  <img src="https://img.shields.io/badge/NeoForge-26.1.2.95-blue" alt="NeoForge 26.1.2.95">
  <img src="https://img.shields.io/badge/Java-25-orange" alt="Java 25">
  <img src="https://img.shields.io/pypi/pyversions/gymcraft" alt="Python versions">
  <img src="https://img.shields.io/badge/gRPC-50051-purple" alt="gRPC">
</p>

---

## 基本架构

```mermaid
flowchart LR
    subgraph CLIENT["外部智能体 / External Agent"]
        direction TB
        POLICY["RL 算法 / LLM"]
        DEMO["gymcraft-demo"]
        PY["Python Client<br/>GymCraftEnv"]
        POLICY --> PY
        DEMO --> PY
    end

    subgraph BRIDGE["gRPC 桥接层 / Bridge"]
        direction TB
        RPC["GymCraftRpcServer<br/>:50051"]
        SERVICE["GymEnvService"]
        SESSION["RpcEnvSessions<br/>连接与重连"]
        RPC --> SERVICE --> SESSION
    end

    subgraph CORE["环境运行时 / Environment Runtime"]
        direction TB
        MANAGER["EnvManager"]
        ENV["McEnv<br/>reset · reward · termination"]
        RUNTIME["AgentRuntime"]
        BATCH["ActionBatchExecutor<br/>顺序批次 · 共享超时"]
        COMPOSER["ObservationComposer"]
        MANAGER --> ENV --> RUNTIME --> BATCH
        COMPOSER --> ENV
    end

    subgraph COMPONENTS["可扩展组件 / Registries"]
        direction TB
        ACTIONS["动作组件<br/>移动 · 战斗 · 方块 · 物品 · 菜单"]
        OBSERVERS["观测组件<br/>自身 · 世界 · 实体 · 方块 · 菜单 · 聊天"]
        STATE["Attachments<br/>背包 · 会话 · 状态"]
    end

    subgraph GAME["Minecraft Server"]
        direction TB
        TICK["Server Tick"]
        ENTITY["Mob / PlayerSimEntity"]
        WORLD["世界 · 物品栏 · 容器 · 聊天"]
        TICK --> ENTITY
        ENTITY <--> WORLD
    end

    PY <-->|protobuf / gRPC| RPC
    SESSION --> MANAGER
    BATCH --> ACTIONS --> ENTITY
    ENTITY --> OBSERVERS --> COMPOSER
    WORLD --> OBSERVERS
    STATE <--> ENTITY
    ENV -.->|按环境装配| ACTIONS
    ENV -.->|按环境装配| OBSERVERS

    classDef client fill:#0284c7,color:#ffffff,stroke:#075985,stroke-width:2px;
    classDef bridge fill:#7c3aed,color:#ffffff,stroke:#5b21b6,stroke-width:2px;
    classDef runtime fill:#2563eb,color:#ffffff,stroke:#1e40af,stroke-width:2px;
    classDef component fill:#059669,color:#ffffff,stroke:#047857,stroke-width:2px;
    classDef game fill:#d97706,color:#ffffff,stroke:#92400e,stroke-width:2px;

    class POLICY,DEMO,PY client;
    class RPC,SERVICE,SESSION bridge;
    class MANAGER,ENV,RUNTIME,BATCH,COMPOSER runtime;
    class ACTIONS,OBSERVERS,STATE component;
    class TICK,ENTITY,WORLD game;
```

- Python Agent 通过 `GymCraftEnv` 连接游戏内已经存在的环境；`Connect` 不会创建新环境。
- 动作从 gRPC 请求进入运行时，按批次顺序执行，并在 Minecraft server tick 中驱动实体。
- 观测组件读取实体与世界状态，经 `ObservationComposer` 汇总后随奖励和终止状态返回。
- 环境、动作和观测均通过 NeoForge 自定义注册表装配，组件状态保存在 attachments 中。

## 兼容性

| Minecraft | NeoForge | Java | Release |
|---|---|---|---|
| 26.1.2 | 26.1.2.95 | 25 | [`v1.3.3+mc26.1.2`](https://github.com/slk3hdio/gymcraft/releases/tag/v1.3.3%2Bmc26.1.2) |
| 1.21.1 | 21.1.250 | 21 | [`v1.3.2+mc1.21.1`](https://github.com/slk3hdio/gymcraft/releases/tag/v1.3.2%2Bmc1.21.1) |

Release 和模组附件统一使用 `<GymCraft版本>+mc<MC版本>` 命名，例如 `v1.3.3+mc26.1.2` 和 `gymcraft-1.3.3+mc26.1.2.jar`。基础 SDK 与模组本体分开发布：Python 客户端由 `py-v<GymCraft版本>` tag 触发 PyPI 发布（例如 `py-v1.4.0` → `gymcraft==1.4.0`），TypeScript 客户端由 `ts-v<GymCraft版本>` tag 触发 npm 发布（例如 `ts-v1.4.0` → `gymcraft@1.4.0`）；两者只取 GymCraft 版本号，默认兼容同一 GymCraft 版本的所有 MC 适配版本，不依赖模组 GitHub Release 事件，也不需要随 MC 版本切换包版本。

## 使用方法

### 1. 启动模组

需要 Java 25。开发环境可直接运行：

```powershell
.\gradlew build
.\gradlew runClient
```

Minecraft 服务端启动后会同时启动 gRPC 服务，默认监听 `localhost:50051`。

### 2. 创建环境

1. 从创造模式的 GymCraft 标签页取得 **Environment Tool** 和 **UUID Copier**。
2. 使用 Environment Tool 右键已有 Mob，打开环境管理界面，选择 `simple_mob`、`parkour_mob`、`iron_mining`、`iron_golem_warden`、`general` 或 `mining` 环境。
3. 在界面中设置六方向范围及方块、实体快照开关，然后挂载环境。默认六方向均为 0，表示空区域，仅捕获 agent 基线；挂载不加载场景。Shift + 右键移除环境。
4. 使用 UUID Copier 右键同一 Mob，取得客户端连接所需的实体 UUID。

也可以在服务器控制台或 RCON 中使用：

```text
/gymcraft env create <target> [type]
/gymcraft env remove <target>
/gymcraft env load <name> [pos]
```

`env create` 指定环境类型挂载已有 Mob；`env load` 从场景文件生成自带 agent、装备和世界区域，并自动首次 reset。加载优先使用同名磁盘场景，否则读取内置场景，例如 `/gymcraft env load iron_mining ~ ~ ~`。

### 3. 选择客户端

#### JavaScript / TypeScript

本地开发需要 Node.js 22+、npm 和可在命令行调用的 `protoc`。在仓库根目录执行以下命令。

```powershell
cd src\main\typescript
npm ci
npm run build
node examples/basic.mjs
```

不传参数时只列出已有环境。执行 `node examples/basic.mjs <实体UUID>` 会连接并重置该环境，执行一次空动作后关闭会话。

TypeScript 和 Python 共用 [environment.toml](src/main/python/environment.example.toml) 格式，默认读取运行目录下的 `.gymcraft/environment.toml`。若 Python 在 `src/main/python` 下运行，可用 `node examples/basic.mjs --environment-config ../python/.gymcraft/environment.toml` 读取同一份文件。文件中配置了实体 UUID 时，该命令会连接并重置对应环境。详见 [Node.js 客户端文档](src/main/typescript/README.md#与-python-共用环境配置)。

#### Python

从 PyPI 安装正式版本：

```powershell
pip install -U gymcraft
```

源码开发时使用 uv 安装：

```powershell
cd src\main\python
uv sync
```

### 4. Python 最小示例

**协议 v2 需要同步更新模组与 Python 或 TypeScript 客户端。** 建连时双方校验版本，旧版客户端无法连接新版服务端。每项动作选择一个固定分支，观测只包含本次实际采样的组件。当前环境支持的组件以连接时返回的空间目录为准。

```python
from gymcraft import Action, GymCraftEnv
from gymcraft.gym.action.components import noop_pb2

env = GymCraftEnv("entity-uuid-here")
observation, info = env.reset(options={
    "disable_vanilla_ai": True,
    "max_actions_per_step": 9,
})

if observation.HasField("self"):
    print(observation.self.health)

observation, reward, terminated, truncated, info = env.step({
    "timeout_seconds": 0.0,
    "actions": [
        Action(noop=noop_pb2.ProtoNoop()),
    ],
})

env.close()
```

异步程序可改用 `AsyncGymCraftEnv`（原生 `grpc.aio`）：通过 `env = await AsyncGymCraftEnv.connect("entity-uuid-here")` 连接，使用 `await env.reset()` / `await env.step()`，并以 `await env.close()` 或 `async with` 释放资源。异步环境列表接口为 `await async_list_environments()`；完整示例见 `src/main/python/README.md`。

`Connect` 只连接现有环境，不会自动创建环境。`disable_vanilla_ai=True` 仅在 reset 后以及一个动作结束到下一个动作开始之间压制原版 AI；动作执行期间会释放该环境级压制，并只保留动作自身声明的细粒度控制策略。

`max_actions_per_step` 默认为 `9`，限制一个 step 接受的最大 action 数量；超限时整批返回 `FAILED`，且不会执行任何一项。设为 `0` 或负数表示不限制。

## 演示 Demo

安装基础包 `gymcraft` 后会安装 `gymcraft-demo` 命令（提供跑酷演示）。Minecraft 服务端、gRPC 服务及目标环境需要已经启动和创建。

```powershell
gymcraft-demo --help
```

| 命令 | 需要的环境 | 用途 |
|---|---|---|
| `gymcraft-demo parkour <entity_uuid>` | `gymcraft:parkour_mob` | 表格 Q-learning 跳跃搭高 |

演示默认读取运行目录下的 [.gymcraft/environment.toml](src/main/python/environment.example.toml)，缺失时自动创建。环境文件保存连接、实体 UUID 和 reset 参数。

LLM 功能（Python `gymcraft_llm` 与 TypeScript `gymcraft-llm`）统一放在独立仓库 [gymcraft-llm](https://github.com/slk3hdio/gymcraft-llm)。Python 侧安装 `pip install "gymcraft-llm"` 后提供另外三个 LLM 演示和 `gymcraft-mcp`（MCP 需 `pip install "gymcraft-llm[mcp]"`）：

| 命令 | 需要的环境 | 用途 |
|---|---|---|
| `gymcraft-llm-demo llm-chat <entity_uuid> --task "..."` | 任意兼容环境 | 通用 Chat Completions 闭环 |
| `gymcraft-llm-demo iron-mining <entity_uuid>` | `gymcraft:iron_mining` | 从空手完成采集、合成并取得粗铁 |
| `gymcraft-llm-demo iron-golem-warden <entity_uuid>` | `gymcraft:iron_golem_warden` | Reflexion 多轮规划与铁傀儡战斗任务 |

LLM 演示还读取 `.gymcraft/llm.toml`（任务与模型参数），缺失时自动创建。从旧版 `gymcraft.llm` 迁移请见 [Python 客户端迁移说明](src/main/python/README.md)。

端到端专项调试脚本位于 `gymcraft-llm` 仓库的 `python/debug/` 目录。

### LLM 演示示例

```powershell
pip install "gymcraft-llm"
gymcraft-llm-demo llm-chat <entity_uuid> --task "beat the game" --api-key <api-key> --base-url https://api.deepseek.com --model deepseek-v4-flash
```

demo 不再在客户端按步数截断，episode 由环境返回的 `terminated`/`truncated` 决定；服务端步数上限由 `reset.options.max_steps` 控制。

填写好两份文件后，可以直接运行 `gymcraft-llm-demo llm-chat`。使用 `--environment-config <path>` 和 `--llm-config <path>` 分别指定文件，命令行显式参数优先。

## 更多文档

- [中英文模组介绍](docs/mod-introduction.md)
- [开发文档](docs/dev/README.md)
