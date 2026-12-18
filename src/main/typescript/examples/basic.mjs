import { actions, GymCraftEnv, listEnvironments } from "../dist/index.js";

const [uuid, address] = process.argv.slice(2);
if (!uuid) {
  // 仅列举，不自动选择并重置他人的环境。
  console.table(await listEnvironments(address));
} else {
  const env = await GymCraftEnv.connect(uuid, address);
  try {
    const { observation } = await env.reset({ seed: 42 });
    console.log("初始观测", observation.header, observation.self);
    const result = await env.step(actions.noop(), { timeoutSeconds: 5 });
    console.log("执行反馈", result.observation.header.lastActions);
    console.log("奖励及终止状态", result.reward, result.terminated, result.truncated);
  } finally {
    await env.close();
  }
}
