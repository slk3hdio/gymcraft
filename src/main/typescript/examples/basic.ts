import { actions, GymCraftEnv, listEnvironments, type Action, type StepResult } from "../dist/index.js";

const [uuid, address] = process.argv.slice(2);
if (!uuid) {
  console.table(await listEnvironments(address));
} else {
  const env = await GymCraftEnv.connect(uuid, address);
  try {
    const { observation } = await env.reset({ seed: 42 });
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
