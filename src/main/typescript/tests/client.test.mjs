import assert from "node:assert/strict";
import test from "node:test";
import { Client, Server, ServerCredentials, status } from "@grpc/grpc-js";
import { actions, GymCraftEnv, listEnvironments } from "../dist/index.js";
import {
  GymEnvServiceService, ConnectResponse, ResetResponse, StepResponse,
} from "../dist/generated/gymcraft/gym/rpc/env_service.js";

const metadata = { env_type: "gymcraft:general", nested: { values: [true, false, 0, null, "中文"] } };
const info = { debug_info: metadata };
const options = { components: { nearby_entities: { radius: 24 } }, nested: metadata };
const gameTick = 9007199254740993n;
const feedback = [
  { index: 0, componentId: "gymcraft:noop", status: "COMPLETED", description: "noop" },
  { index: 1, componentId: "gymcraft:jump", status: "FAILED", description: "失败" },
];

/** 在临时端口启动真实 gRPC 传输，按测试上下文回收服务，返回地址及捕获的请求。 */
async function serve(t, overrides = {}) {
  const server = new Server();
  const requests = [];
  server.addService(GymEnvServiceService, {
    /** 返回乱序的已连接与空闲环境。 */
    listEnvironments(call, done) {
      done(null, { environments: [
        { entityUuid: "b", envType: "gymcraft:mining", connected: true },
        { entityUuid: "a", envType: "gymcraft:general", connected: false },
      ] });
    },
    /** 记录连接请求，按给定顺序下发空间目录。 */
    connect({ request }, done) {
      requests.push(request);
      done(null, ConnectResponse.create({
        protocolVersion: 2, sessionId: "session", entityUuid: request.entityUuid, metadata,
        actionSpace: { components: [{ componentId: "gymcraft:noop" }, { componentId: "gymcraft:jump" }] },
        observationSpace: { components: [{ componentId: "gymcraft:self" }] },
      }));
    },
    /** 记录重置参数，返回含大整数的初始观测。 */
    reset({ request }, done) {
      requests.push(request);
      done(null, ResetResponse.create({ observation: { header: { gameTick } }, info }));
    },
    /** 记录动作批次，返回逐项反馈、调试信息与截断标记。 */
    step({ request }, done) {
      requests.push(request);
      done(null, StepResponse.create({
        observation: { header: { gameTick, lastActions: feedback } },
        reward: 1.25, terminated: false, truncated: true, info,
      }));
    },
    /** 记录待关闭的会话 ID，返回成功。 */
    closeSession({ request }, done) {
      requests.push(request);
      done(null, { closed: true });
    },
    ...overrides,
  });
  t.after(() => server.forceShutdown());
  const port = await new Promise((resolve, reject) => {
    server.bindAsync("127.0.0.1:0", ServerCredentials.createInsecure(),
      (error, port) => error ? reject(error) : resolve(port));
  });
  return { address: "127.0.0.1:" + port, requests };
}

/** 验证连接时的元数据、结构化空间快照和可选 seed 的存在性。 */
test("列举、连接、重置及关闭", async t => {
  const { address, requests } = await serve(t);
  const close = t.mock.method(Client.prototype, "close");
  assert.deepEqual(await listEnvironments(address), [
    { entityUuid: "a", envType: "gymcraft:general", connected: false },
    { entityUuid: "b", envType: "gymcraft:mining", connected: true },
  ]);
  assert.equal(close.mock.callCount(), 1);
  const env = await GymCraftEnv.connect("a", address);
  assert.deepEqual(requests, [{ entityUuid: "a", protocolVersion: 2 }]);
  assert.equal(env.entityUuid, "a");
  assert.equal(env.address, address);
  assert.equal(env.sessionId, "session");
  assert.deepEqual(env.remoteMetadata, metadata);
  assert.deepEqual(env.actionSpaceSpec.components.map(c => c.componentId), ["gymcraft:noop", "gymcraft:jump"]);
  assert.equal(env.observationSpaceSpec.components[0].componentId, "gymcraft:self");
  const initial = await env.reset({ seed: 0, options });
  assert.deepEqual(initial.info, info);
  assert.equal(initial.observation.header.gameTick, gameTick);
  assert.deepEqual(requests[1], { sessionId: "session", seed: 0, options });
  await env.reset();
  assert.equal(requests[2].seed, undefined);
  await assert.rejects(env.reset({ seed: 2 ** 31 }), RangeError);
  await env.close();
  await env.close();
  assert.equal(env.sessionId, "");
  assert.equal(close.mock.callCount(), 2);
  assert.deepEqual(requests.slice(3), [{ sessionId: "session" }]);
  await assert.rejects(env.step([]), /已关闭/);
  await assert.rejects(env.reset(), /已关闭/);
});

/** 在真实序列化路径验证顺序、超时、反馈及空批次语义。 */
test("单动作、动作批次和空批次", async t => {
  const { address, requests } = await serve(t);
  const env = await GymCraftEnv.connect("a", address);
  const batch = [actions.noop(), actions.jump()];
  const result = await env.step(batch, { timeoutSeconds: 2.5 });
  assert.equal(result.reward, 1.25);
  assert.equal(result.terminated, false);
  assert.equal(result.truncated, true);
  assert.deepEqual(result.info, info);
  assert.deepEqual(result.observation.header.lastActions, feedback);
  await env.step(actions.respawn());
  await env.step([]);
  await assert.rejects(env.step([], { timeoutSeconds: NaN }), RangeError);
  await env.close();
  assert.equal(requests[1].sessionId, "session");
  assert.deepEqual(requests[1].actions, batch);
  assert.equal(requests[1].timeoutSeconds, 2.5);
  assert.equal(requests[2].actions[0].kind.$case, "respawn");
  assert.equal(requests[2].timeoutSeconds, 0);
  assert.deepEqual(requests[3].actions, []);
});

/** 用指定状态码构造会返回原始错误描述的 RPC 处理器。 */
function fail(code) {
  return (call, done) => done({ code, details: "模拟错误" });
}

/** 验证列表查询和建连失败后均回收独立通道。 */
test("查询及连接错误保留状态码并释放通道", async t => {
  const { address } = await serve(t, {
    listEnvironments: fail(status.UNAVAILABLE),
    connect: fail(status.ALREADY_EXISTS),
  });
  const close = t.mock.method(Client.prototype, "close");
  await assert.rejects(listEnvironments(address), { code: status.UNAVAILABLE, details: "模拟错误" });
  await assert.rejects(GymCraftEnv.connect("a", address), { code: status.ALREADY_EXISTS, details: "模拟错误" });
  assert.equal(close.mock.callCount(), 2);
});

/** 验证失败的动作不会重发，关闭失败后仍释放通道并阻止再次请求。 */
test("会话丢失和关闭异常", async t => {
  const step = t.mock.fn(fail(status.NOT_FOUND));
  const { address } = await serve(t, {
    reset: fail(status.INVALID_ARGUMENT), step, closeSession: fail(status.UNKNOWN),
  });
  const close = t.mock.method(Client.prototype, "close");
  const env = await GymCraftEnv.connect("a", address);
  await assert.rejects(env.reset(), { code: status.INVALID_ARGUMENT });
  await assert.rejects(env.step(actions.jump()), { code: status.NOT_FOUND });
  assert.equal(step.mock.callCount(), 1);
  await assert.rejects(env.close(), { code: status.UNKNOWN });
  await env.close();
  assert.equal(close.mock.callCount(), 1);
  await assert.rejects(env.reset(), /已关闭/);
});

/** 旧版服务端忽略版本号时，客户端应释放已创建的会话。 */
test("拒绝旧协议并关闭会话", async t => {
  const { address, requests } = await serve(t, {
    /** 模拟仅返回会话 ID 的旧服务端。 */
    connect(call, done) {
      done(null, ConnectResponse.create({ sessionId: "legacy" }));
    },
  });
  await assert.rejects(GymCraftEnv.connect("a", address), /协议版本/);
  assert.deepEqual(requests, [{ sessionId: "legacy" }]);
});
