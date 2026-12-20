import {
  actions, GymCraftEnv, loadEnvironmentConfig, type GymCraftConfig, type Observation, type StepResult,
} from "../dist/index.js";

// 只参与 tsc 检查，验证公开类型和互斥分支。
declare const obs: Observation;
declare const env: GymCraftEnv;
const config: GymCraftConfig = loadEnvironmentConfig();
const connection: Promise<GymCraftEnv> = GymCraftEnv.connect(config, { entityUuid: "a" });
GymCraftEnv.connect("a", config.environment.address);
env.reset(config.reset);
// @ts-expect-error TOML 的 entity_uuid 在类型接口中使用驼峰命名
GymCraftEnv.connect(config, { entity_uuid: "a" });
const tick: bigint = obs.header.gameTick;
const entityId: number | undefined = obs.nearbyEntities?.entities[0]?.entityId;
const result: Promise<StepResult> = env.step([actions.jump(), actions.noop()] as const);
actions.lookAt({ slot: { slotId: 0 } });
actions.openMenu({ self: {} });
actions.useItem();
actions.useItem({ entity: { entityId: 2 } });
actions.moveTo({ x: 0, y: 1, z: 2 });
// @ts-expect-error 视线目标不能同时指定两个分支
actions.lookAt({ entity: { entityId: 1 }, slot: { slotId: 2 } });
// @ts-expect-error 菜单必须指定目标
actions.openMenu({});
// @ts-expect-error 使用物品不支持槽位目标
actions.useItem({ slot: { slotId: 0 } });
// @ts-expect-error 缺失目标坐标
actions.moveTo({ x: 1, y: 2 });
// @ts-expect-error 会话 ID 必须是 bigint
actions.closeMenu({ sessionId: 42 });
// @ts-expect-error 公开的会话属性只读
env.entityUuid = "another";
// @ts-expect-error Struct 不能表示 bigint
env.reset({ options: { game_tick: 1n } });
// @ts-expect-error 未选择分支的动作不能提交
env.step({ kind: undefined });
// @ts-expect-error 动作分支与消息名必须一致
env.step({ kind: { $case: "jump", noop: {} } });
