import { credentials, type ServiceError } from "@grpc/grpc-js";
import {
  GymEnvServiceClient, ProtocolVersion, type ConnectResponse, type ListEnvironmentsResponse, type ResetResponse, type StepResponse,
} from "./generated/gymcraft/gym/rpc/env_service.js";
import { unpackObservation } from "./observations.js";
import { DEFAULT_ADDRESS, validateSeed } from "./config.js";
import type {
  Action, ComponentSpaceSet, EnvironmentConfig, EnvironmentInfo, GymCraftConfig, JsonObject,
  ResetOptions, ResetResult, StepOptions, StepResult,
} from "./types.js";

/** 用给定地址创建独立的明文通道，禁用请求重试，避免重复执行动作。 */
function openClient(address: string): GymEnvServiceClient {
  if (!address.trim()) throw new TypeError("未提供 gRPC 地址");
  return new GymEnvServiceClient(address, credentials.createInsecure(), { "grpc.enable_retries": 0 });
}

/** 调用已绑定客户端的单次 RPC，返回响应或保留原始 gRPC 错误。 */
function unary<Q, R>(
  call: (request: Q, done: (error: ServiceError | null, response: R) => void) => void,
  request: Q,
): Promise<R> {
  return new Promise((resolve, reject) => {
    call(request, (error, response) => error ? reject(error) : resolve(response));
  });
}

/** 查询给定地址的所有已挂载环境，返回按实体 UUID 升序排列的概要列表。 */
export async function listEnvironments(address = DEFAULT_ADDRESS): Promise<EnvironmentInfo[]> {
  const client = openClient(address);
  try {
    const result: ListEnvironmentsResponse = await unary(client.listEnvironments.bind(client), {});
    return result.environments.sort((a, b) => a.entityUuid.localeCompare(b.entityUuid));
  } finally {
    client.close();
  }
}

/**
 * 持有一个已存在环境的 RPC 会话，通过 connect 建立连接。
 * 调用方应依次等待 reset 和 step 结束，并在 finally 中关闭会话。
 */
export class GymCraftEnv {
  readonly entityUuid: string;
  readonly remoteMetadata: JsonObject;
  readonly actionSpaceSpec: ComponentSpaceSet;
  readonly observationSpaceSpec: ComponentSpaceSet;
  #sessionId: string;

  /** 从已连接的客户端、地址及服务端响应提取会话和空间快照。 */
  private constructor(
    private readonly client: GymEnvServiceClient,
    readonly address: string,
    response: ConnectResponse,
  ) {
    if (!response.sessionId) throw new Error("服务端未返回会话 ID");
    this.#sessionId = response.sessionId;
    this.entityUuid = response.entityUuid;
    this.remoteMetadata = response.metadata ?? {};
    this.actionSpaceSpec = response.actionSpace ?? { components: [] };
    this.observationSpaceSpec = response.observationSpace ?? { components: [] };
  }

  /** 返回当前会话 ID，关闭后为空字符串。 */
  get sessionId(): string {
    return this.#sessionId;
  }

  /** 根据实体 UUID 和地址连接已有环境，返回未自动重置的会话。 */
  static connect(entityUuid: string, address?: string): Promise<GymCraftEnv>;
  /** 使用共享环境配置建立会话，显式给出的 UUID 和地址优先于文件值。 */
  static connect(config: GymCraftConfig, overrides?: Partial<EnvironmentConfig>): Promise<GymCraftEnv>;
  /** 统一解析两种连接方式，重置参数由调用方在 reset 时显式传入。 */
  static async connect(
    target: string | GymCraftConfig,
    params?: string | Partial<EnvironmentConfig>,
  ): Promise<GymCraftEnv> {
    const base = typeof target === "string" ? { entityUuid: target, address: DEFAULT_ADDRESS } : target.environment;
    const overrides = typeof params === "string" ? { address: params } : params;
    const entityUuid = overrides?.entityUuid ?? base.entityUuid;
    const address = overrides?.address ?? base.address;
    if (!entityUuid?.trim()) throw new TypeError("未提供实体 UUID，请传入参数或配置 environment.entity_uuid");
    const client = openClient(address);
    try {
      const response: ConnectResponse = await unary(client.connect.bind(client), {
        entityUuid, protocolVersion: ProtocolVersion.TYPED_COMPONENTS,
      });
      if (response.protocolVersion !== ProtocolVersion.TYPED_COMPONENTS) {
        // 旧服务端会忽略版本字段，主动释放它已经分配的会话。
        if (response.sessionId) {
          await unary(client.closeSession.bind(client), { sessionId: response.sessionId }).catch(() => undefined);
        }
        throw new Error("GymCraft 协议版本不匹配，请同步更新服务端和客户端");
      }
      return new GymCraftEnv(client, address, response);
    } catch (error) {
      client.close();
      throw error;
    }
  }

  /** 返回可用于请求的会话 ID，拒绝使用已关闭的环境。 */
  #requireSession(): string {
    if (!this.#sessionId) throw new Error("环境会话已关闭");
    return this.#sessionId;
  }

  /** 根据可选的种子和环境参数重置，返回初始观测及调试信息。 */
  async reset({ seed, options = {} }: ResetOptions = {}): Promise<ResetResult> {
    const sessionId = this.#requireSession();
    if (seed !== undefined) validateSeed(seed);
    const result: ResetResponse = await unary(this.client.reset.bind(this.client), { sessionId, seed, options });
    return { observation: unpackObservation(result.observation), info: result.info ?? {} };
  }

  /** 提交单个动作或有序动作序列及共享超时，返回观测、奖励、终止标志与调试信息。 */
  async step(
    actionOrActions: Action | readonly Action[],
    { timeoutSeconds = 0 }: StepOptions = {},
  ): Promise<StepResult> {
    const sessionId = this.#requireSession();
    if (!Number.isFinite(timeoutSeconds) || !Number.isFinite(Math.fround(timeoutSeconds))) {
      throw new RangeError("超时必须为有限浮点数");
    }
    const actions = "kind" in actionOrActions ? [actionOrActions] : [...actionOrActions];
    const result: StepResponse = await unary(this.client.step.bind(this.client), { sessionId, actions, timeoutSeconds });
    return {
      observation: unpackObservation(result.observation),
      reward: result.reward,
      terminated: result.terminated,
      truncated: result.truncated,
      info: result.info ?? {},
    };
  }

  /** 幂等关闭服务端会话，RPC 失败时也释放本地通道。 */
  async close(): Promise<void> {
    if (!this.#sessionId) return;
    const sessionId = this.#sessionId;
    this.#sessionId = "";
    try {
      await unary(this.client.closeSession.bind(this.client), { sessionId });
    } finally {
      this.client.close();
    }
  }
}
