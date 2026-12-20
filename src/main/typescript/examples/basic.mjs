import { parseArgs } from "node:util";
import { actions, GymCraftEnv, listEnvironments, loadEnvironmentConfig } from "../dist/index.js";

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
    console.log("初始观测", observation.header, observation.self);
    const result = await env.step(actions.noop(), { timeoutSeconds: 5 });
    console.log("执行反馈", result.observation.header.lastActions);
    console.log("奖励及终止状态", result.reward, result.terminated, result.truncated);
  } finally {
    await env.close();
  }
}
