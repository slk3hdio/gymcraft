import type { Observation } from "./observations.js";

export type { Action, LookAtTarget, OpenMenuTarget, UseItemTarget, MenuMove } from "./actions.js";
export type { Observation } from "./observations.js";
export type { EnvironmentInfo } from "./generated/gymcraft/gym/rpc/env_service.js";
export type {
  ProtoActionFeedback as ActionFeedback,
  ProtoObservationHeader as ObservationHeader,
} from "./generated/gymcraft/gym/observation/observation.js";
export type {
  ProtoComponentSpaceSet as ComponentSpaceSet,
  ProtoComponentSpace as ComponentSpace,
  ProtoSpaceSpec as SpaceSpec,
  ProtoFieldSpec as FieldSpec,
} from "./generated/gymcraft/gym/space/space_spec.js";

/** Struct 保留服务端定义的原始键名，数值遵循 JSON 的双精度语义。 */
export type JsonValue = string | number | boolean | null | JsonValue[] | JsonObject;
export interface JsonObject {
  [key: string]: JsonValue;
}

export interface ResetOptions {
  seed?: number;
  options?: JsonObject;
}

/** 从 [environment] 读取的连接参数，实体 UUID 也可以在连接时提供。 */
export interface EnvironmentConfig {
  address: string;
  entityUuid?: string;
}

/** 与 Python 共用的环境配置，reset 可直接传给 GymCraftEnv.reset。 */
export interface GymCraftConfig {
  environment: EnvironmentConfig;
  reset: ResetOptions & { options: JsonObject };
}

export interface StepOptions {
  /** 整批动作共享的游戏内超时秒数，非正数表示不限时。 */
  timeoutSeconds?: number;
}

export interface ResetResult {
  observation: Observation;
  info: JsonObject;
}

export interface StepResult extends ResetResult {
  reward: number;
  terminated: boolean;
  truncated: boolean;
}
