import type { ProtoMcObservation, ProtoObservationHeader } from "./generated/gymcraft/gym/observation/observation.js";

/** 观测头始终存在，组件由环境按需提供。 */
export type Observation = Partial<ProtoMcObservation> & { header: ProtoObservationHeader };

/** 校验服务端观测头，返回仅包含实际采样字段的观测，保留空消息。 */
export function unpackObservation(raw: ProtoMcObservation | undefined): Observation {
  if (!raw?.header) throw new Error("服务端未返回观测或观测头");
  const result: Observation = { header: raw.header };
  for (const [key, value] of Object.entries(raw)) {
    if (value !== undefined) Object.assign(result, { [key]: value });
  }
  return result;
}
