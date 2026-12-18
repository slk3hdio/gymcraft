import { ProtoSelfState } from "./generated/gymcraft/gym/observation/components/self.js";
import { ProtoWorldState } from "./generated/gymcraft/gym/observation/components/world.js";
import { ProtoNearbyEntities } from "./generated/gymcraft/gym/observation/components/nearby_entities.js";
import { ProtoNearbyBlocks } from "./generated/gymcraft/gym/observation/components/nearby_blocks.js";
import { ProtoNearbyItems } from "./generated/gymcraft/gym/observation/components/nearby_items.js";
import { ProtoMenuObservation } from "./generated/gymcraft/gym/observation/components/menu.js";
import { ProtoInterestingBlocks } from "./generated/gymcraft/gym/observation/components/interesting_blocks.js";
import { ProtoRecentChat } from "./generated/gymcraft/gym/observation/components/chat.js";
import { ProtoHealthLog } from "./generated/gymcraft/gym/observation/components/health_log.js";
import type { ProtoMcObservation, ProtoObservationHeader } from "./generated/gymcraft/gym/observation/observation.js";

/** 组件注册表同时决定公开属性名及其解包类型。 */
const components = {
  "gymcraft:self": { key: "self", codec: ProtoSelfState },
  "gymcraft:world": { key: "world", codec: ProtoWorldState },
  "gymcraft:nearby_entities": { key: "nearbyEntities", codec: ProtoNearbyEntities },
  "gymcraft:nearby_blocks": { key: "nearbyBlocks", codec: ProtoNearbyBlocks },
  "gymcraft:nearby_items": { key: "nearbyItems", codec: ProtoNearbyItems },
  "gymcraft:menu": { key: "menu", codec: ProtoMenuObservation },
  "gymcraft:interesting_blocks": { key: "interestingBlocks", codec: ProtoInterestingBlocks },
  "gymcraft:chat": { key: "chat", codec: ProtoRecentChat },
  "gymcraft:health_log": { key: "healthLog", codec: ProtoHealthLog },
} as const;

type Component = typeof components[keyof typeof components];
export type Observation = { header: ProtoObservationHeader } & {
  [C in Component as C["key"]]?: ReturnType<C["codec"]["decode"]>;
};

/** 校验服务端观测的头部和 Any 类型，返回只包含实际到达组件的观测对象。 */
export function unpackObservation(raw: ProtoMcObservation | undefined): Observation {
  if (!raw?.header) throw new Error("服务端未返回观测或观测头");
  const result: Observation = { header: raw.header };
  for (const [id, payload] of Object.entries(raw.components)) {
    if (!Object.hasOwn(components, id)) throw new Error(`未识别的观测组件 ${id}`);
    const { key, codec } = components[id as keyof typeof components];
    if (!payload.typeUrl.endsWith("/" + codec.$type)) {
      throw new Error(`观测组件 ${id} 类型不匹配，期望 ${codec.$type}，收到 ${payload.typeUrl}`);
    }
    Object.assign(result, { [key]: codec.decode(payload.value) });
  }
  return result;
}
