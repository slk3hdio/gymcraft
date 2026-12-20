import assert from "node:assert/strict";
import { execFile } from "node:child_process";
import { mkdirSync, mkdtempSync, readFileSync, rmSync, writeFileSync } from "node:fs";
import { tmpdir } from "node:os";
import { join } from "node:path";
import test from "node:test";
import { fileURLToPath } from "node:url";
import { promisify } from "node:util";
import { Client, Server, ServerCredentials, status } from "@grpc/grpc-js";
import { actions, GymCraftEnv, listEnvironments, loadEnvironmentConfig } from "../dist/index.js";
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

/** 为当前测试返回隔离的运行目录，结束后清理其中的临时配置。 */
function configDirectory(t) {
  const dir = mkdtempSync(join(tmpdir(), "gymcraft-ts-"));
  t.after(() => rmSync(dir, { recursive: true, force: true }));
  return dir;
}

/** 直接读取 Python 客户端使用的示例，确保跨语言共享字段与默认值。 */
test("读取共用的环境配置示例", async () => {
  const config = loadEnvironmentConfig(fileURLToPath(new URL("../../python/environment.example.toml", import.meta.url)));
  assert.deepEqual(config.environment, { address: "localhost:50051" });
  assert.equal(config.reset.seed, undefined);
  assert.equal(config.reset.options.max_steps, 512);
  assert.equal(config.reset.options.disable_vanilla_ai, true);
  assert.deepEqual(config.reset.options.components.interesting_blocks, { max_blocks: 8, max_visited: 1024 });
  await assert.rejects(GymCraftEnv.connect(config), /environment.entity_uuid/);
});

/** 首次加载自动建目录和模板，重读保留用户修改且不共享选项对象。 */
test("创建和重读环境配置", t => {
  const path = join(configDirectory(t), "nested", "environment.toml");
  assert.deepEqual(loadEnvironmentConfig(path), {
    environment: { address: "localhost:50051" }, reset: { options: {} },
  });
  const content = '[reset.options]\nfuture_option = ["中文", { enabled = false }]\n';
  writeFileSync(path, content);
  loadEnvironmentConfig(path).reset.options.future_option.length = 0;
  assert.deepEqual(loadEnvironmentConfig(path).reset.options.future_option, ["中文", { enabled: false }]);
  assert.equal(readFileSync(path, "utf8"), content);
});

/** 非法的连接参数、种子、组件表或 TOML 必须在建连前报告文件与字段。 */
test("拒绝跨配置字段和非法配置值", t => {
  const path = join(configDirectory(t), "environment.toml");
  for (const [source, field] of [
    ['task = "old"', "task"], ["[llm]", "llm"], ["environment.port = 1", "port"],
    ['environment.address = "  "', "environment.address"], ["environment.entity_uuid = 0", "environment.entity_uuid"],
    ["reset.seed = true", "reset.seed"], ["reset.seed = 1.0", "reset.seed"],
    ["reset.seed = 2147483648", "reset.seed"], ["reset.options = []", "reset.options"],
    ["reset.options.components = 1", "reset.options.components"],
    ["reset.options.components.move_to = 0", "reset.options.components.move_to"],
    ["reset.options.nested = [2026-01-01]", "reset.options.nested[0]"],
    ["[environment", "environment.toml"],
  ]) {
    writeFileSync(path, source);
    assert.throws(() => loadEnvironmentConfig(path), error =>
      error.message.includes(path) && error.message.includes(field), source);
  }
});

/** 通过真实 RPC 验证文件值和显式覆盖，连接时不主动重置环境。 */
test("共享配置驱动连接和重置", async t => {
  const { address, requests } = await serve(t);
  const path = join(configDirectory(t), "environment.toml");
  writeFileSync(path, `[environment]
address = "${address}"
entity_uuid = "configured"
[reset]
seed = 0
[reset.options.components."gymcraft:move_to"]
speed = 1.5
`);
  const config = loadEnvironmentConfig(path);
  const env = await GymCraftEnv.connect(config);
  try {
    assert.deepEqual(requests, [{ entityUuid: "configured", protocolVersion: 2 }]);
    await env.reset(config.reset);
    assert.deepEqual(requests[1], {
      sessionId: "session", seed: 0, options: { components: { "gymcraft:move_to": { speed: 1.5 } } },
    });
  } finally {
    await env.close();
  }
  const other = await GymCraftEnv.connect(
    { ...config, environment: { ...config.environment, address: "" } }, { entityUuid: "override", address },
  );
  assert.equal(other.entityUuid, "override");
  await other.close();
});

/** 用独立工作目录验证示例的默认路径、仅列举行为与显式指定的配置路径。 */
test("示例无参只列举，指定文件后使用配置中的 UUID 和 reset 参数", async t => {
  const { address, requests } = await serve(t);
  const cwd = configDirectory(t);
  const script = fileURLToPath(new URL("../examples/basic.mjs", import.meta.url));
  const run = promisify(execFile);
  // 根目录的旧文件不参与默认加载。
  writeFileSync(join(cwd, "environment.toml"), "invalid TOML");
  mkdirSync(join(cwd, ".gymcraft"));
  writeFileSync(join(cwd, ".gymcraft", "environment.toml"), `[environment]\naddress = "${address}"\nentity_uuid = "unused"`);
  await run(process.execPath, [script], { cwd });
  assert.deepEqual(requests, []);
  writeFileSync(join(cwd, "shared.toml"), `[environment]\naddress = "${address}"\nentity_uuid = "a"\n[reset]\nseed = -2`);
  await run(process.execPath, [script, "--environment-config", "shared.toml"], { cwd });
  assert.equal(requests[0].entityUuid, "a");
  assert.equal(requests[1].seed, -2);
});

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
