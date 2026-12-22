# GymCraft Node.js 客户端

JavaScript 和 TypeScript 共用一个 ESM 入口，直接连接游戏内的 GymCraft gRPC 服务。该包以 npm 包名 `gymcraft` 发布，运行时无需 Python 或 protoc。

## 安装

```sh
npm install gymcraft
```

版本号与主模组及 PyPI 包 `gymcraft` 保持一致；同一版本可能对应多个 Minecraft 适配发行版，npm 上只发布一次。npm 包由独立的 `ts-v<GymCraft版本>` tag 触发 `.github/workflows/typescript.yml` 发布，与模组 Release 事件无关。

```js
import { GymCraftEnv } from "gymcraft";
```

## 从源码构建

准备 Node.js 22+、npm 和包含标准 protobuf 定义的 `protoc`。本机验证版本为 Node.js 22.19、protoc 35.0。在仓库根目录运行以下命令。

```powershell
cd src\main\typescript
protoc --version
npm ci
npm run build
node examples/basic.mjs
```

最后一条命令读取当前目录的 `.gymcraft/environment.toml`，文件缺失时创建默认模板。无参数运行只列出指定地址（默认 `localhost:50051`）上的环境，即使文件中有 UUID 也不会重置。若列表为空，请先在游戏里使用环境工具或 `/gymcraft env create` 挂载环境。选择一个可重置的空闲环境，将下面的占位符替换为它的 UUID。

```powershell
node examples/basic.mjs <实体UUID> localhost:50051
node --experimental-strip-types examples/basic.ts <实体UUID> localhost:50051
```

两个示例传入 UUID 后都会调用 `reset`，这会恢复游戏内的环境基线。TS 示例直接运行需支持 `--experimental-strip-types` 的 Node.js 版本，例如 22.19。也可以在自己的 TS 工程中导入构建好的 JS，类型声明位于同目录。

## 与 Python 共用环境配置

两个客户端都从进程当前工作目录读取 `.gymcraft/environment.toml`。可直接使用 [共用示例](../python/environment.example.toml)。如果 Python 在 `src/main/python` 运行，进入 `src/main/typescript` 后可直接指定同一份文件，无需复制。

```powershell
node examples/basic.mjs --environment-config ../python/.gymcraft/environment.toml
node --experimental-strip-types examples/basic.ts --environment-config ../python/.gymcraft/environment.toml
```

**显式指定文件且其中有 `environment.entity_uuid` 时，两个示例都会连接并重置该实体。** 未提供 UUID 时只列举环境。可在命令末尾追加 `<实体UUID> [地址]` 覆盖文件中的连接参数。

```js
import { GymCraftEnv, loadEnvironmentConfig } from "./dist/index.js";

const config = loadEnvironmentConfig("../python/.gymcraft/environment.toml");
const env = await GymCraftEnv.connect(config);
try {
  const { observation } = await env.reset(config.reset);
  console.log(observation.header.gameTick);
} finally {
  await env.close();
}
```

- `loadEnvironmentConfig(path?)` 同步读入配置，路径省略时使用 `.gymcraft/environment.toml`。文件缺失时自动创建父目录和模板，已有文件不会被覆盖。
- TOML 中的 `environment.entity_uuid` 映射为 `config.environment.entityUuid`，也可通过 `GymCraftEnv.connect(config, { entityUuid, address })` 覆盖。列举环境使用 `listEnvironments(config.environment.address)`。
- 和 Python 一样，连接后显式调用 `env.reset(config.reset)` 才会发送配置中的种子和选项。`reset.seed` 为可选 int32 整数，`reset.options` 中的键名原样透传，组件 ID 可以带 `gymcraft:` 前缀。
- 文件顶层仅接受 `[environment]` 和 `[reset]`。任务提示词与模型参数归 Python 的 `.gymcraft/llm.toml` 管理。

## 连接与交互

将以下代码放在本目录的 `.mjs` 文件中，运行时传入实体 UUID。

```js
import { GymCraftEnv, actions } from "./dist/index.js";

const env = await GymCraftEnv.connect(process.argv[2]);
try {
  const { observation } = await env.reset({
    seed: 42,
    options: { components: { nearby_entities: { radius: 24 } } },
  });
  console.log(observation.header.gameTick, observation.self?.health);

  const result = await env.step([
    actions.moveTo({ x: 10, y: 64, z: 20 }),
    actions.lookAt({ block: { x: 11, y: 64, z: 20 } }),
    actions.jump(),
  ], { timeoutSeconds: 10 });
  console.log(result.observation.header.lastActions);
  console.log(result.reward, result.terminated, result.truncated);
} finally {
  await env.close();
}
```

此例要求环境启用所用动作和 `nearby_entities` 观测。坐标为绝对世界坐标，请按测试场地调整。

| 异步调用 | 返回值与行为 |
|---|---|
| `listEnvironments(address?)` | 返回含 `entityUuid`、`envType`、`connected` 的列表 |
| `GymCraftEnv.connect(entityUuid, address?)` | 连接已有环境，连接本身不会创建环境或触发重置 |
| `env.reset({ seed?, options? }?)` | 返回 `{ observation, info }`，支持省略种子或显式传入 0 |
| `env.step(actionOrActions, { timeoutSeconds? }?)` | 返回 `{ observation, reward, terminated, truncated, info }` |
| `env.close()` | 释放会话与底层通道，保留游戏内环境，可重复调用 |

- `env.entityUuid`、`env.address`、`env.sessionId` 和 `env.remoteMetadata` 提供当前会话信息。关闭后会话 ID 为空字符串。
- `env.actionSpaceSpec.components` 和 `env.observationSpaceSpec.components` 保留服务端声明顺序。可用 `componentId` 查看已启用的组件。它们是连接时的快照，重置参数变更后以服务端校验为准。
- 同一会话请按顺序等待调用完成。单个动作可直接传给 `step`，例如 `await env.step(actions.noop())`。空数组按空操作处理。共享超时按游戏刻计算，默认 0，非正数不限时。批次在首个未完成动作处停止。
- 动作执行状态见 `observation.header.lastActions`。RPC 失败会抛出保留 `code` 和 `details` 的 gRPC 错误，SDK 不会自动重发动作。当前使用明文 gRPC，请在可信网络中使用。

## 动作和观测

| 功能 | `actions` 工厂 |
|---|---|
| 移动与查看 | `stepMove`、`moveTo`、`swimTo`、`jump`、`lookAt` |
| 战斗与生存 | `attackOnce`、`setAttackTarget`、`respawn` |
| 方块与物品 | `breakBlock`、`setBlock`、`pickUpItem`、`dropItem`、`useItem`、`updateInterestingBlocks` |
| 菜单 | `openMenu`、`closeMenu`、`moveMenuItem`、`clickMenuButton` |
| 聊天与等待 | `sendChat`、`waitPlayerMessage`、`noop` |

`lookAt` 的目标为 `block`、`entity` 或 `slot`，`openMenu` 的目标为 `block`、`entity` 或 `self`。每次选择一个分支。`useItem` 可针对方块或实体，也可无目标调用。

```js
actions.lookAt({ slot: { slotId: 0 } });
actions.openMenu({ self: {} });
actions.useItem({ entity: { entityId: 123 } });
actions.useItem();
actions.closeMenu({ sessionId: 123n });
```

观测总是包含 `header`。其余属性按环境实际返回情况提供，包括 `self`、`world`、`nearbyEntities`、`nearbyBlocks`、`nearbyItems`、`menu`、`interestingBlocks`、`chat` 和 `healthLog`。未采样的属性为 `undefined`，已采样的列表可能为空。

协议 v2 需要同步升级模组和客户端。连接时双方校验版本。动作工厂的调用方式保持不变，返回值使用生成的互斥联合类型。可通过 `action.kind.$case` 读取分支名，如 `moveTo`。

游戏刻和菜单会话 ID 等 64 位整数使用 `bigint`。记录 JSON 日志时可使用 `JSON.stringify(result, (_, v) => typeof v === "bigint" ? v.toString() : v)`。环境选项、元数据和 `info` 是普通 JSON 对象，保留 `max_actions_per_step` 等原始键名，不支持 `bigint`。

## 开发和验证

- `npm run generate` 枚举 [共享协议](../proto/) 下的所有消息并生成 TypeScript 桩。
- `npm run build` 自动生成协议并编译到 `dist/`，公开入口为 `dist/index.js` 和 `dist/index.d.ts`。
- `npm run typecheck` 严格检查 SDK、TS 示例与类型用例。
- `npm test` 运行构建、类型检查、组件测试和本机临时 gRPC 服务测试，无需启动 Minecraft。

修改协议后重新构建，新增组件时同步更新顶层协议字段、对应的动作工厂与测试。请勿手改或提交 `src/generated/`、`dist/`、`node_modules/`。
