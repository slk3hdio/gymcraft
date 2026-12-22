# GymCraft 开发文档

本文档收录根 README 中省略的实现细节，供环境、动作、观测和 Python 客户端开发使用。

## 运行架构

GymCraft 由共享 protobuf、Java 服务端模组和 Python 客户端组成：

```mermaid
graph LR
    Proto["Proto<br/>动作 / 观测 / RPC"] --> Java["Java 模组<br/>EnvManager / AgentRuntime"]
    Proto --> Python["Python 客户端<br/>GymCraftEnv"]
    Python <--> |"gRPC :50051"| Java
    Java <--> World["Minecraft Mob / World"]
```

`GymCraftRpcServer` 随服务端启动。`GymEnvService.Connect` 根据实体 UUID 查找
`EnvManager` 中已经存在的环境并建立独占会话，不负责创建环境。

一次 step 的主要流程如下：

1. Python 将动作组件打包为 `ProtoMcAction` 并通过 gRPC 提交。
2. `AgentRuntime` 将请求排队，等待受控实体的 tick。
3. entity tick 前执行动作并应用 Controller/环境级 AI 控制策略。
4. entity tick 后收集 `ProtoMcObservation`，计算奖励和终止状态。
5. gRPC 返回 Gymnasium 五元组所需的数据。

## 代码结构

```text
src/main/
├── java/io/github/mousemeya/gymcraft/
│   ├── gym/action/         动作调度器与组件 Controller
│   ├── gym/observation/    观测组合器与组件 Creator
│   ├── gym/env/            McEnv、环境实现与实体快照
│   ├── gym/runtime/        AgentRuntime tick 调度
│   ├── gym/rpc/            gRPC 服务与会话
│   ├── gym/fakeplayer/     FakePlayer 执行者、状态同步、库存桥接与事务
│   ├── gym/menu/           逻辑菜单会话与菜单适配器（session/ 会话与槽位、bridge/ self 菜单、adapter/ 按钮适配）
│   ├── gym/inventory/      Agent 统一物品栏布局
│   └── registry/           动作、观测、环境自定义注册表
├── proto/                  protobuf 与 GymEnvService 定义
└── python/                 uv 管理的 Python 客户端、demo 与调试脚本
```

核心类：

| 类 | 职责 |
|---|---|
| `EnvManager` | 按实体 UUID 管理环境生命周期 |
| `AbstractMcEnv` | 实现通用 reset/step、奖励与终止扩展点 |
| `AgentRuntime` | 在服务端 tick 中执行动作、维持策略并生成观测 |
| `ActionDispatcher` | 校验和分发 protobuf 动作组件 |
| `ObservationComposer` | 聚合环境启用的观测组件 |
| `EntitySnapshot` | reset 时重建相同 UUID 的受控 Mob |

### Mob 附件与专属背包

组件会话状态直接以 NeoForge attachment 挂在 Mob 上（`registry/ModAttachments` 注册，
经 `mob.getData`/`setData`/`removeData` 读写），每次操作取当前实体实例，reset 换实体后天然归零。

`AGENT_BACKPACK` 为 27 格持久化专属背包：由环境在构造器经初始化参数（`Consumer<Mob>`，
基线冻结前执行）传入 `AgentInventoryLayout::ensureBackpack` 为无原生容器的 Mob 建立一次
（场景环境的 agent 背包随场景文件 NBT 自带），此后凭实体 NBT 存活——reset 从基线快照
恢复、跨维度由原版复制。槽位编号为装备槽 `0..7` 之后的 `8..34`；不初始化背包的环境
（如 parkour_mob）agent 只有装备槽，村民、马等继续使用原生容器。
背包死亡时由 `AgentBackpackHooks` 进入正常掉落；环境 reset 恢复创建
环境时的快照。`DAMAGE_LOG` 为纯运行时附件，由 `gymcraft:health_log` 观测组件在
观测时懒创建并增量消费（reset 换实体后归零）；各组件所需的附件一律由组件自建自理，
环境侧只负责声明背包。

## 注册表与组件

新增类型必须注册到相应入口：

- 动作：`ActionComponents`
- 观测：`ObservationCreators`
- 环境：`EnvFactories`

### 动作组件

| 注册 ID | 说明 |
|---|---|
| `gymcraft:step_move` | 单 tick 前进、横移、视角和跳跃控制 |
| `gymcraft:look_at` | 将当前视线对准实体、掉落物或方块 |
| `gymcraft:use_item` | 固定使用主手持有物向方块、实体或自身使用物品（不选槽位、不换物品）；食物药水等待消费完成，详见[使用物品动作](../use-item-action.md) |
| `gymcraft:move_to` | 使用寻路移动到目标方块，目标按原版 `findSurfacePosition` 语义修正为可站立位置（实心方块上移到其上方可站面、空气格吸附到支撑面、液体等非固体格保持原格），按 Mob 脚部位置到修正后目标的三维欧氏距离判定到达；实际停止距离为 `max(stop_distance, 0.1)` 格（含请求为 0 的情况），避免浮点精确相等和末段越过中心导致绕圈。目标发生方块层面修正时完成 description 携带 `(adjusted to standable surface)` 提示、details 的 `target_correction` 报告修正码（`raised_above_solid`/`snapped_to_support`）、`requested` 报告原始请求坐标；诊断同时保留请求值与 `effective_stop_distance`；连续 40 tick 未接近当前路径节点或最终目标时有限重规划，最多重试 3 次后失败 |
| `gymcraft:swim_to` | 参数、目标修正与判定同 `move_to`（两栖导航自身无终点列扫描修正，由 GymCraft 统一补齐），但使用两栖寻路（原版海龟同款）：水中、深水起点或目标在彼岸时仍可规划路径，陆地等价 `move_to`；动作期间临时换用三维游泳移动控制（海豚/青蛙同款，结束自动恢复），不切换游泳姿态。深水垂直岸沿（无坡度直壁）爬升能力有限，优先经岸坡/台阶出水 |
| `gymcraft:set_attack_target` | 设置实体攻击目标 |
| `gymcraft:attack_once` | 执行一次近战攻击 |
| `gymcraft:noop` | 空操作 |
| `gymcraft:jump` | 提交一次跳跃意图 |
| `gymcraft:break_block` | 固定使用主手持有物挖掘（不选槽位、不换物品），通过 FakePlayer 复用原版方块破坏逻辑；空手主手即空手挖掘 |
| `gymcraft:set_block` | 校验距离和实体碰撞后放置方块；物品栏任一槽位有匹配方块物品即可，放置前自动换到主手 |
| `gymcraft:update_interesting_blocks` | 原子地批量添加或移除 Agent 感兴趣的方块类型 |
| `gymcraft:send_chat` | 以受控 Mob 的显示名称向全服聊天栏发送纯文本消息；正文最长 256 个 UTF-16 单元 |
| `gymcraft:wait_player_message` | 待机（抑制自主行为）等待指定玩家在聊天栏发送消息；只等待动作开始之后的新消息（历史消息不触发完成），玩家名匹配忽略大小写，完成 details 携带消息内容/发送者/序号与游戏刻；等待无自身时限，超时由 step 的 `timeout_seconds` 统一中断 |
| `gymcraft:open_menu` | 打开方块、实体或自身逻辑菜单 |
| `gymcraft:close_menu` | 关闭逻辑菜单会话 |
| `gymcraft:move_menu_item` | 在逻辑菜单槽位之间移动物品 |
| `gymcraft:click_menu_button` | 操作已适配菜单的按钮 |

`move_to` / `swim_to` 会自动把请求坐标取整到所在方块并按可站立语义修正：传入 `x=10, z=20` 等价于 `x=10.5, z=20.5`；请求格为实心方块时目标上移到其上方可站面（y+1），为空气时吸附到下方支撑面之上。
`move_to` 与 `pick_up_item` 在路径被清除、替换或卡住时最多自动重规划 3 次；终态的 `action_state.details`
包含 `navigation_reason`、`repath_attempts`、`path_owned`、`path_can_reach`、当前距离（`distance`，三维欧氏距离）与最后路径终点，可用于区分不可达、外部清路和无进展。
`pick_up_item` 在智能体或目标掉落物任一处于水中时自动切换两栖寻路与游泳移动控制器（语义对齐 `swim_to`），下水/上岸、物品被水流冲上岸/入水等水状态中途翻转时按当前状态切换导航任务；双方都在陆地时保持地面导航（语义对齐 `move_to`）。

### 观测组件

| 注册 ID | 说明 |
|---|---|
| `gymcraft:self` | 生命、位置、速度、姿态和目标等自身状态 |
| `gymcraft:world` | 时间、天气、维度，所在群系/结构的注册 ID，以及附近已加载区块中的结构起点（注册 ID + 包围盒中心坐标 + 距离） |
| `gymcraft:nearby_entities` | 一定范围内的实体 |
| `gymcraft:nearby_blocks` | 空气连通域中可见的方块表面 |
| `gymcraft:interesting_blocks` | 空气连通域中已标记为感兴趣的可见方块表面 |
| `gymcraft:menu` | 当前逻辑菜单、槽位、属性和按钮 |
| `gymcraft:chat` | 最近聊天栏消息窗口（玩家聊天、`/say`、广播类 `/tellraw` 与系统消息；仅捕获多接收者广播，指令回显与私发内容被过滤） |

环境构造函数可以通过 `actionComponent(factory)` 和 `observationComponent(factory)`
获取当前环境专属组件实例，再覆盖观测半径、上限、移动速度或交互距离等默认参数。

## 环境与 AI 控制

当前环境包括：

- `gymcraft:simple_mob`：暴露通用动作和观测组件。
- `gymcraft:parkour_mob`：提供受限训练场、方块资源、上升奖励和 Q-learning demo。
- `gymcraft:iron_mining`：从空物品栏开始采集木石、制作工具并以取得粗铁为目标。
- `gymcraft:iron_golem_warden`：在玻璃围墙战斗场中用发放的 4 铁块 + 雕刻南瓜建造铁傀儡，
  战斗期间用铁锭治疗铁傀儡（原版交互 +25 生命/锭），Warden 死亡即成功；Agent 本体无攻击动作。

`reset(options={"disable_vanilla_ai": true})` 会在 reset 后以及相邻动作之间的空闲期压制
Goal flags、寻路和关键 Brain memory，同时保留移动、重力与跳跃物理。动作开始时会释放
该环境级压制，执行期间仅由当前动作 Controller 按需控制原版行为；动作进入终态后恢复空闲期压制。

`reset(options={"max_actions_per_step": 1})` 可限制一个 step 最多执行的动作数量（默认 9，
<=0 表示不限制）。空批次仍按 noop 推进一个 tick，超限批次则在执行任何组件前整体返回 `FAILED`。

## gRPC 接口

服务定义位于 `src/main/proto/gymcraft/gym/rpc/env_service.proto`。

| RPC | 说明 |
|---|---|
| `Connect` | 连接已存在环境，返回会话 ID、metadata 和动作/观测空间 |
| `Reset` | 传入 seed/options，重建实体并返回初始观测 |
| `Step` | 提交动作，返回观测、奖励、terminated、truncated 和 info |
| `CloseSession` | 释放独占会话 |

动作和观测使用 protobuf；`options`、`metadata` 与 `info` 使用 `google.protobuf.Struct`
（`map<string, Value>`），客户端直接得到嵌套键值字典，无需 JSON 字符串二次编解码。
实体在 RUNNING 动作期间死亡时，当前 `Step` 会立即返回 `terminated=true` 和 `entity died`；
实体在动作间死亡时，则由下一次 `Step` 返回同一终态。两种情况都不会把正常 episode 终态
映射为 gRPC `FAILED_PRECONDITION`。
common config 中的 `rpcEnabled` 和 `rpcPort` 控制服务启用状态与端口。

## Python 客户端与 Demo

Python 包位于 `src/main/python/src/gymcraft`。核心包含同步和异步 gRPC 客户端、环境配置和协议类型。`reset()` 返回二元组，`step()` 返回 Gymnasium 五元组。

主仓库的 Python 包只包含基础 SDK；LLM 子包 `gymcraft_llm` 位于独立仓库 [gymcraft-llm](https://github.com/slk3hdio/gymcraft-llm) 的 `python/` 目录（PyPI 包名 `gymcraft-llm`，依赖 PyPI `gymcraft`），核心模块不得导入 LLM 包。默认路径相对于运行目录，`gymcraft.config` 读取 `.gymcraft/environment.toml`，`gymcraft_llm.config` 读取 `.gymcraft/llm.toml`（含 `task`）。共用的 TOML 校验位于基础包 `_toml.py`。参见 [配置与迁移说明](../../src/main/python/README.md)。

`uv sync` 默认安装基础 SDK 的开发依赖。用 `uv run --no-dev gymcraft-demo parkour --help` 检查基础安装。LLM 演示与 MCP 服务由 `gymcraft-llm` 包的 `gymcraft-llm-demo` 与 `gymcraft-mcp`（`gymcraft-llm[mcp]`）提供。TypeScript 侧同样只有 `src/main/typescript` 的基础 SDK 在本仓库，LLM 包 `gymcraft-llm` 位于独立仓库 `packages/typescript/`。

```powershell
cd src\main\python
uv sync
uv run gymcraft-demo parkour <entity_uuid> --episodes 200
```

`gymcraft.demos.parkour_q_learning` 使用表格 Q-learning 训练 `parkour_mob`：

- 状态包含相对高度、落地状态、邻近方块、剩余资源和水平偏移。
- 动作包含跳跃、脚下放置、空操作和四向小步移动。
- reset 固定传入 `disable_vanilla_ai=True`。
- 参数可配置回合数、目标高度、方块数量、学习率、折扣率和探索率。

`gymcraft-llm` 仓库 `python/debug` 下的脚本用于逐项验证动作和观测，不作为稳定公共 API。

`gymcraft-llm-demo iron-mining`（`gymcraft-llm` Python 包）连接 `iron_mining` 环境，通过通用 Chat Completions API
驱动完整工具链任务，并可使用 `--trace` 保存 JSONL 轨迹。

`gymcraft-llm-demo iron-golem-warden` 连接 `iron_golem_warden` 环境，按
Reflexion（arXiv:2303.11366）范式运行多 trial：每 trial 失败后由同一 LLM 从轨迹摘要
生成文字反思，反思累积进下一 trial 的任务提示，直到 Warden 被击杀或达到 `--max-trials`。

`nearby_entities` 观测的每个实体视图携带 `health`/`max_health` 字段（`entity_view.proto`）。

## 菜单交互

逻辑菜单不要求真实客户端打开 Screen。统一 `slot_id` 包含装备槽、Mob 容器槽和菜单槽；
移动物品及点击按钮前必须基于最新 `gymcraft:menu` 观测进行 stale 校验。
`open_menu(self)` 复用原版 $2\times2$ 合成语义：Agent 槽位编号保持不变，结果槽和
四个输入槽依次排在 `AgentInventoryLayout.size()` 之后。普通 27 格背包 Mob 的结果槽
为 `35`，输入槽为 `36..39`。
合成菜单通过 category 暴露槽位语义：结果槽为 `menu/crafting/result`，输入槽
使用“数字行 + 字母列”定位，如 `menu/crafting/input/1a`。self 2x2 范围为
`1a..2b`，工作台 3x3 范围为 `1a..3c`；行列均从左上角开始。

详细设计见 [菜单交互实现方案](../menu-interaction-implementation-plan.md)。

## 构建与验证

```powershell
# Java 编译与构建
.\gradlew compileJava
.\gradlew build

# protobuf 变更后重新生成 Python 桩
.\gradlew generatePythonStubs

# Python 类型检查（基础 SDK）
cd src\main\python
uv run mypy src tests

# Python wheel/sdist
cd ..\..\..
.\gradlew packagePython

# 无客户端 GameTest
.\gradlew runGameTestServer
```

无头服务器测试需要设置 `pause-when-empty-seconds=-1`，并 forceload 受控 Mob 所在区块，
否则服务端可能暂停 tick，导致 gRPC step 长时间等待。

## 相关资料

- [菜单交互实现方案](../menu-interaction-implementation-plan.md)
- [村民 Brain 分析](../villager-brain-analysis.md)
- NeoForge 参考文档：`repo/Documentation`
- Minecraft 26.1 反编译源码：`repo/minecraft-source-1.26`

## 技术版本

- Minecraft 26.1
- NeoForge 26.1.2.95 (Minecraft 26.1.2)
- Java 25 / Gradle 9.2.1
- Python 3.11+ / uv / Gymnasium / grpcio

### 批量菜单移动

`gymcraft:move_menu_item` 使用 `ProtoMoveMenuItem(session_id=..., moves=[...])`。
`moves` 为非空数组，每项使用 `ProtoMoveMenuItem.Move(source_slot_id=..., target_slot_id=..., count=..., repeat=...)`。
旧的顶层移动字段已移除，客户端需要重新生成桩并迁移到数组。

执行前统一检查所有涉及槽位的观测基线；过期或槽位不存在则整批拒绝。
随后按数组顺序执行，后项能使用前项的产出。某项失败后停止，已完成项不回滚。
每项 `repeat` 为 0/1 时移动一次，重复过程中源耗尽或目标已满沿用提前结束语义。
返回 `requested_moves`、`completed_moves`、`results`，执行失败时额外返回从 0 开始的 `failed_move_index`。

LLM 命令示例：`/move_menu_item 1 8 9 3` 与 `/move_menu_item 1 9 10 2 4` 两条语句按顺序合并为一个动作，表示先移动 3 个，再将第二项重复 4 次；同批次多条语句必须使用同一 `session_id`。
