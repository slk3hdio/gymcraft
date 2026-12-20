import { existsSync, mkdirSync, readFileSync, writeFileSync } from "node:fs";
import { dirname } from "node:path";
import { parse, type TomlTable, type TomlValue } from "smol-toml";
import type { GymCraftConfig, JsonObject, JsonValue } from "./types.js";

export const DEFAULT_ADDRESS = "localhost:50051";

// 保持与 Python 自动创建的精简模板一致，不预设受控实体或任务参数。
const TEMPLATE = `# GymCraft 环境配置。

[environment]
address = "${DEFAULT_ADDRESS}"
# entity_uuid = "00000000-0000-0000-0000-000000000000"

[reset]
# seed = 0

[reset.options]
# disable_vanilla_ai = true
`;

/** 为缺失的 path 独占创建默认模板，保留并发创建的文件及已有内容。 */
function ensureFile(path: string): void {
  if (existsSync(path)) return;
  mkdirSync(dirname(path), { recursive: true });
  try {
    writeFileSync(path, TEMPLATE, { flag: "wx" });
  } catch (error) {
    if ((error as NodeJS.ErrnoException).code !== "EEXIST") throw error;
  }
}

/** 校验指定字段为 TOML 表，可选的 allowed 列表用于拒绝未知键。 */
function table(value: TomlValue, path: string, allowed?: string[]): TomlTable {
  if (typeof value !== "object" || Array.isArray(value) || value instanceof Date) {
    throw new TypeError(`${path} 必须是表`);
  }
  if (allowed) {
    for (const key of Object.keys(value)) {
      if (!allowed.includes(key)) throw new TypeError(`${path} 存在未知键 ${key}`);
    }
  }
  return value;
}

/** 返回连接字段原文，拒绝类型错误或仅含空白的值。 */
function nonEmptyString(value: TomlValue, path: string): string {
  if (typeof value !== "string" || !value.trim()) throw new TypeError(`${path} 必须为非空字符串`);
  return value;
}

/** 检查配置或运行时给出的种子能否写入协议的 int32 字段。 */
export function validateSeed(seed: number): void {
  if (!Number.isInteger(seed) || seed < -2147483648 || seed > 2147483647) {
    throw new RangeError("reset.seed 必须为 int32 整数");
  }
}

/** 将 TOML 选项递归转换为 Struct 值，保留键名，并在错误中给出完整字段路径。 */
function jsonValue(value: TomlValue, path: string): JsonValue {
  if (typeof value === "bigint") return Number(value);
  if (typeof value === "string" || typeof value === "boolean") return value;
  if (typeof value === "number" && Number.isFinite(value)) return value;
  if (Array.isArray(value)) return value.map((v, i) => jsonValue(v, `${path}[${i}]`));
  if (typeof value === "object" && !(value instanceof Date)) return jsonTable(value, path);
  throw new TypeError(`${path} 必须是 JSON 可表示的值`);
}

/** 将指定 TOML 表复制为普通 JSON 对象，供 reset.options 透传。 */
function jsonTable(data: TomlTable, path: string): JsonObject {
  return Object.fromEntries(Object.entries(data).map(([key, value]) => [key, jsonValue(value, `${path}.${key}`)]));
}

/** 从根表提取连接和重置参数，只校验组件配置的表结构，具体选项交给服务端。 */
function decodeConfig(data: TomlTable): GymCraftConfig {
  table(data, "<root>", ["environment", "reset"]);
  const env = table(data.environment ?? {}, "environment", ["address", "entity_uuid"]);
  const reset = table(data.reset ?? {}, "reset", ["seed", "options"]);
  const options = table(reset.options ?? {}, "reset.options");
  if (options.components !== undefined) {
    const components = table(options.components, "reset.options.components");
    for (const [id, params] of Object.entries(components)) {
      table(params, `reset.options.components.${id}`);
    }
  }

  const config: GymCraftConfig = {
    environment: { address: nonEmptyString(env.address ?? DEFAULT_ADDRESS, "environment.address") },
    reset: { options: jsonTable(options, "reset.options") },
  };
  if (env.entity_uuid !== undefined) {
    config.environment.entityUuid = nonEmptyString(env.entity_uuid, "environment.entity_uuid");
  }
  if (reset.seed !== undefined) {
    // 启用 bigint 解析后，能区分 TOML 整数 1 和浮点数 1.0。
    if (typeof reset.seed !== "bigint") throw new TypeError("reset.seed 必须是整数");
    config.reset.seed = Number(reset.seed);
    validateSeed(config.reset.seed);
  }
  return config;
}

/** 同步加载与 Python 共用的环境配置。path 默认位于运行目录的 .gymcraft 下，缺失时创建模板。 */
export function loadEnvironmentConfig(path = ".gymcraft/environment.toml"): GymCraftConfig {
  ensureFile(path);
  const bytes = readFileSync(path);
  try {
    const text = new TextDecoder("utf-8", { fatal: true }).decode(bytes);
    return decodeConfig(parse(text, { integersAsBigInt: true, unsafeKeyBehaviour: "throw" }));
  } catch (error) {
    throw new Error(`环境配置文件 ${path} 无效：${error instanceof Error ? error.message : error}`, { cause: error });
  }
}
