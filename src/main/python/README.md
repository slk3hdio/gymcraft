# GymCraft Python RPC Client

本目录是 GymCraft 的基础 Python SDK，提供同步/异步 gRPC 客户端、环境配置与协议类型，发布为 PyPI 包 `gymcraft`。LLM 工具包（动作 DSL、观测渲染、Chat Completions 封装、LLM 演示与 MCP 服务）已迁移到独立仓库 [gymcraft-llm](https://github.com/slk3hdio/gymcraft-llm) 的 `python/` 子包，PyPI 分发名为 `gymcraft-llm`、导入名为 `gymcraft_llm`。

Python 包仅使用 GymCraft 版本号（如 `gymcraft==1.3.0`），不带 Minecraft 版本后缀，默认兼容同一 GymCraft 版本的所有 MC 适配版本。GitHub Release 与模组附件使用 `<GymCraft版本>+mc<MC版本>` 命名；Python 包由独立的 `py-v<GymCraft版本>` tag 触发 `.github/workflows/python.yml` 发布，与模组 Release 事件无关；同一个 Python 版本只向 PyPI 发布一次。

## 安装

| 命令 | 功能 |
|---|---|
| `pip install gymcraft` | 同步和异步客户端、协议类型、`environment.toml` 配置与跑酷演示 |
| `pip install "gymcraft-llm"` | LLM 环境 wrapper、动作 DSL、模板渲染、Chat Completions 与三个 LLM 演示（独立包） |
| `pip install "gymcraft-llm[mcp]"` | 在 `gymcraft-llm` 基础上增加 `gymcraft-mcp` 环境交互服务 |

从源码开发时，`uv sync` 安装测试、类型检查工具：

```powershell
cd src\main\python
uv sync
```

生成 gRPC 桩并打包：

```powershell
# from repository root
.\gradlew generatePythonStubs
.\gradlew packagePython
```

也可以直接用 uv 构建（需先运行过 `generatePythonStubs`，仓库已跟踪生成桩）：

```powershell
cd src\main\python
uv build
```

## 使用

游戏内用 EnvToolItem 创建环境后，按实体 UUID 连接：

```python
from gymcraft import Action, GymCraftEnv
from gymcraft.gym.action.components import noop_pb2

env = GymCraftEnv("entity-uuid-here")
obs, reset_info = env.reset(options={
    "disable_vanilla_ai": True,
    "max_actions_per_step": 9,
})  # Disable vanilla AI only while waiting between actions; defaults to False.
self_state = obs.self if obs.HasField("self") else None

obs, reward, terminated, truncated, step_info = env.step({
    "timeout_seconds": 0.0,  # seconds; <= 0 means no limit
    "actions": [
        Action(noop=noop_pb2.ProtoNoop()),
    ],
})
env.close()
```

异步程序可使用原生 `grpc.aio` 版本。通过 `await AsyncGymCraftEnv.connect(...)` 建立会话，再 await `reset()` / `step()`；实例支持 `async with`，退出时自动关闭会话和 channel。`await async_list_environments()` 提供对应的异步环境列表查询。

```python
import asyncio

from gymcraft import AsyncGymCraftEnv, single_action
from gymcraft.gym.action.components import noop_pb2


async def main() -> None:
    env = await AsyncGymCraftEnv.connect("entity-uuid-here")
    async with env:
        obs, reset_info = await env.reset(options={"disable_vanilla_ai": True})
        obs, reward, terminated, truncated, step_info = await env.step(
            single_action("gymcraft:noop", noop_pb2.ProtoNoop())
        )


asyncio.run(main())
```

同步 `GymCraftEnv` 与上述异步 API 可同时使用，二者的请求、观测类型和返回结构一致。

### 协议 v2 说明

请同时升级模组和客户端。连接时双方检查协议版本，版本不兼容时连接失败。

- `reset()` 返回 `(observation, info)`，`step()` 返回 `(observation, reward, terminated, truncated, info)`。
- `Observation` 是生成的 `ProtoMcObservation`。通过 `obs.header`、`obs.self`、`obs.nearby_blocks` 访问消息。先用 `obs.HasField("nearby_blocks")` 判断是否采样，已采样的列表可以为空。读取缺席字段会得到默认消息。
- `Action` 是生成的 `ProtoMcAction`。每项动作选择一个 `kind` 分支。动态调用可用 `make_action("gymcraft:noop", noop_pb2.ProtoNoop())`，组件 ID 和消息类型必须匹配。
- `env.step(action)`、`env.step([action, action])` 和上面的批次字典均可使用。批次按顺序执行，支持重复动作，共享 `timeout_seconds`。空列表等待一刻，未选择分支的空动作会被拒绝。
- `env.action_space_spec` 和 `env.observation_space_spec` 保留完整组件注册 ID。协议提供的字段可能未在当前环境中启用。

`max_actions_per_step` 默认为 `9`，限制每个 step 最多接受的 action 数量；超限批次会整体失败且不产生动作副作用，空批次 noop 仍可使用。设为 `0` 或负数表示不限制。

`gymcraft:update_interesting_blocks` 可通过 `add_block_ids` / `remove_block_ids` 批量维护当前 Agent 关注的方块类型；`gymcraft:interesting_blocks` 返回附近匹配类型的可见 `ProtoBlockView`。

## 环境配置文件（TOML）

`load_environment_config()` 读取运行目录下的 `.gymcraft/environment.toml`，包含 gRPC 连接和 reset 参数。缺失时自动创建模板；文件不写入 `task` 或 LLM 配置。示例见 [environment.example.toml](environment.example.toml)。

```toml
[environment]
address = "localhost:50051"
# entity_uuid = "..."          # 也可由命令行位置参数提供

[reset]
# seed = 0

[reset.options]
disable_vanilla_ai = true
max_actions_per_step = 5
max_steps = 512                 # 服务端环境步数上限（gymcraft:mining 等）

[reset.options.components.move_to]
speed = 1.0

[reset.options.components.nearby_blocks]
max_blocks = 20
```

跑酷演示只读取环境配置：

```powershell
gymcraft-demo parkour <entity_uuid>
```

## 从包含 `gymcraft.llm` 的旧版本迁移

- 基础包 `gymcraft` 不再包含 `gymcraft.llm` 子包、`gymcraft[llm]`/`gymcraft[mcp]` extra 或 `gymcraft-mcp` 命令。
- 安装 `pip install "gymcraft-llm"`（MCP 用 `pip install "gymcraft-llm[mcp]"`），将 `from gymcraft.llm import ...` 全部改为 `from gymcraft_llm import ...`；`gymcraft_llm` 的公开类名与函数签名保持不变。
- `gymcraft-demo llm-chat` / `iron-mining` / `iron-golem-warden` 改为 `gymcraft-llm-demo llm-chat` / `iron-mining` / `iron-golem-warden`（同样位于 `gymcraft-llm` 包）；`gymcraft-mcp` 命令名不变。
- `.gymcraft/llm.toml` 格式不变，由 `gymcraft_llm.load_llm_config()` 读取；`environment.toml` 仍由基础包 `load_environment_config()` 读取。
- 端到端调试脚本位于 `gymcraft-llm` 仓库的 `python/debug/`。

## 检查

```powershell
uv run mypy src tests
uv run python -m unittest discover -s tests -v
```

GitHub Actions 执行桩生成、mypy、单元测试与打包，并上传构建产物为 `gymcraft-python-dist` artifact。
