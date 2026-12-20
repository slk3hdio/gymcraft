import { parseArgs } from "node:util";
import { actions, GymCraftEnv, listEnvironments, loadEnvironmentConfig, type Action, type StepResult } from "../dist/index.js";

const { values, positionals: [entityUuid, address] } = parseArgs({
  options: { "environment-config": { type: "string" } },
  allowPositionals: true,
});
const path = values["environment-config"];
const config = loadEnvironmentConfig(path);
// 无参数时始终只列举。显式指定配置文件时可用文件内的 UUID 进入环境。
if (!entityUuid && (!path || !config.environment.entityUuid)) {
  console.table(await listEnvironments(address ?? config.environment.address));
} else {
  const env = await GymCraftEnv.connect(config, { entityUuid, address });
  try {
    const { observation } = await env.reset(config.reset);
    console.log("初始游戏刻", observation.header.gameTick);
    const batch: Action[] = [actions.noop()];
    // 仅当环境支持查看且自身位置可见时，查看脚下的方块。
    const self = observation.self;
    const canLook = env.actionSpaceSpec.components.some(c => c.componentId === "gymcraft:look_at");
    if (self && canLook) {
      batch.push(actions.lookAt({
        block: { x: Math.floor(self.x), y: Math.floor(self.y) - 1, z: Math.floor(self.z) },
      }));
    }
    const result: StepResult = await env.step(batch, { timeoutSeconds: 5 });
    console.log("执行反馈", result.observation.header.lastActions);
    console.log("奖励及终止状态", result.reward, result.terminated, result.truncated);
  } finally {
    await env.close();
  }
}
