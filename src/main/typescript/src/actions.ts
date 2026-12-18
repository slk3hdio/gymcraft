import { ProtoAttackOnce } from "./generated/gymcraft/gym/action/components/attack_once.js";
import { ProtoBreakBlock } from "./generated/gymcraft/gym/action/components/break_block.js";
import { ProtoClickMenuButton } from "./generated/gymcraft/gym/action/components/click_menu_button.js";
import { ProtoCloseMenu } from "./generated/gymcraft/gym/action/components/close_menu.js";
import { ProtoDropItem } from "./generated/gymcraft/gym/action/components/drop_item.js";
import { ProtoJump } from "./generated/gymcraft/gym/action/components/jump.js";
import { ProtoLookAt } from "./generated/gymcraft/gym/action/components/look_at.js";
import { ProtoMoveMenuItem, type Move } from "./generated/gymcraft/gym/action/components/move_menu_item.js";
import { ProtoMoveTo } from "./generated/gymcraft/gym/action/components/move_to.js";
import { ProtoNoop } from "./generated/gymcraft/gym/action/components/noop.js";
import { ProtoOpenMenu } from "./generated/gymcraft/gym/action/components/open_menu.js";
import { ProtoPickUpItem } from "./generated/gymcraft/gym/action/components/pick_up_item.js";
import { ProtoRespawn } from "./generated/gymcraft/gym/action/components/respawn.js";
import { ProtoSendChat } from "./generated/gymcraft/gym/action/components/send_chat.js";
import { ProtoSetAttackTarget } from "./generated/gymcraft/gym/action/components/set_attack_target.js";
import { ProtoSetBlock } from "./generated/gymcraft/gym/action/components/set_block.js";
import { ProtoStepMove } from "./generated/gymcraft/gym/action/components/step_move.js";
import { ProtoSwimTo } from "./generated/gymcraft/gym/action/components/swim_to.js";
import { ProtoUpdateInterestingBlocks } from "./generated/gymcraft/gym/action/components/update_interesting_blocks.js";
import { ProtoUseItem } from "./generated/gymcraft/gym/action/components/use_item.js";
import { ProtoWaitPlayerMessage } from "./generated/gymcraft/gym/action/components/wait_player_message.js";
import type { ProtoMcAction } from "./generated/gymcraft/gym/action/action.js";

/** 一个已打包的动作，直接用于单次或批量 step。 */
export type Action = {
  componentId: string;
  payload: NonNullable<ProtoMcAction["payload"]>;
};

type WithDefaults<T, K extends keyof T> = Omit<T, K> & Partial<Pick<T, K>>;
type Target<T extends { $case: string }, Keys extends string = T["$case"]> =
  T extends unknown ? Omit<T, "$case"> & Partial<Record<Exclude<Keys, T["$case"]>, never>> : never;

export type LookAtTarget = Target<NonNullable<ProtoLookAt["target"]>>;
export type OpenMenuTarget = Target<NonNullable<ProtoOpenMenu["target"]>>;
export type UseItemTarget = Target<NonNullable<ProtoUseItem["target"]>>;
export type MenuMove = WithDefaults<Move, "repeat">;

/** 用组件短名、生成的消息编解码器和参数构造包含标准 Any 的动作。 */
function pack<T>(
  name: string,
  codec: { $type: string; encode: (value: T) => { finish: () => Uint8Array } },
  value: NoInfer<T>,
): Action {
  return {
    componentId: `gymcraft:${name}`,
    payload: { typeUrl: `type.googleapis.com/${codec.$type}`, value: codec.encode(value).finish() },
  };
}

/** 检查 JS 调用方传入的目标是否只含一个允许的分支，否则抛出类型错误。 */
function checkTarget(input: object, allowed: string[]): void {
  const keys = Object.keys(input ?? {});
  const key = keys[0];
  if (keys.length !== 1 || !allowed.includes(key) || !Reflect.get(input, key)) {
    throw new TypeError(`必须指定且仅指定一个目标（${allowed.join("、")}）`);
  }
}

/** 内置动作工厂，组件 ID 与消息类型在各自的工厂中一一对应。 */
export const actions = {
  /** 返回前往指定坐标的动作，可设置停止距离。 */
  moveTo(input: WithDefaults<ProtoMoveTo, "stopDistance">): Action {
    return pack("move_to", ProtoMoveTo, ProtoMoveTo.create(input));
  },
  /** 返回游向指定坐标的动作，可设置停止距离。 */
  swimTo(input: WithDefaults<ProtoSwimTo, "stopDistance">): Action {
    return pack("swim_to", ProtoSwimTo, ProtoSwimTo.create(input));
  },
  /** 返回按指定前进、横移、转向及跳跃输入移动一步的动作。 */
  stepMove(input: Partial<ProtoStepMove>): Action {
    return pack("step_move", ProtoStepMove, ProtoStepMove.create(input));
  },
  /** 返回查看实体、方块或物品栏槽位的动作。 */
  lookAt(input: LookAtTarget): Action {
    checkTarget(input, ["block", "entity", "slot"]);
    return pack("look_at", ProtoLookAt, {
      target: input.block ? { $case: "block", block: input.block }
        : input.entity ? { $case: "entity", entity: input.entity }
        : { $case: "slot", slot: input.slot },
    });
  },
  /** 返回按实体 ID 或 UUID 设置攻击目标的动作，省略参数时清除目标。 */
  setAttackTarget(input: Partial<ProtoSetAttackTarget> = {}): Action {
    return pack("set_attack_target", ProtoSetAttackTarget, ProtoSetAttackTarget.create(input));
  },
  /** 返回破坏指定坐标方块的动作。 */
  breakBlock(input: ProtoBreakBlock): Action {
    return pack("break_block", ProtoBreakBlock, input);
  },
  /** 返回在指定坐标放置给定方块的动作。 */
  setBlock(input: ProtoSetBlock): Action {
    return pack("set_block", ProtoSetBlock, input);
  },
  /** 返回对指定实体发动一次攻击的动作。 */
  attackOnce(input: ProtoAttackOnce): Action {
    return pack("attack_once", ProtoAttackOnce, input);
  },
  /** 返回空动作。 */
  noop(): Action {
    return pack("noop", ProtoNoop, {});
  },
  /** 返回跳跃动作。 */
  jump(): Action {
    return pack("jump", ProtoJump, {});
  },
  /** 返回打开方块、实体或自身物品栏菜单的动作。 */
  openMenu(input: OpenMenuTarget): Action {
    checkTarget(input, ["block", "entity", "self"]);
    return pack("open_menu", ProtoOpenMenu, {
      target: input.block ? { $case: "block", block: input.block }
        : input.entity ? { $case: "entity", entity: input.entity }
        : { $case: "self", self: input.self },
    });
  },
  /** 返回关闭指定菜单会话的动作。 */
  closeMenu(input: ProtoCloseMenu): Action {
    return pack("close_menu", ProtoCloseMenu, input);
  },
  /** 返回在指定菜单会话内依次执行给定槽位移动的动作。 */
  moveMenuItem(input: { sessionId: bigint; moves: MenuMove[] }): Action {
    return pack("move_menu_item", ProtoMoveMenuItem, ProtoMoveMenuItem.create(input));
  },
  /** 返回点击指定菜单会话中给定按钮的动作。 */
  clickMenuButton(input: ProtoClickMenuButton): Action {
    return pack("click_menu_button", ProtoClickMenuButton, input);
  },
  /** 返回拾取指定掉落物实体的动作。 */
  pickUpItem(input: ProtoPickUpItem): Action {
    return pack("pick_up_item", ProtoPickUpItem, input);
  },
  /** 返回丢出指定槽位物品的动作，未给出数量时丢出整组。 */
  dropItem(input: WithDefaults<ProtoDropItem, "count">): Action {
    return pack("drop_item", ProtoDropItem, ProtoDropItem.create(input));
  },
  /** 返回使用手持物品的动作，允许省略方块或实体目标。 */
  useItem(input?: UseItemTarget): Action {
    if (input !== undefined) checkTarget(input, ["block", "entity"]);
    return pack("use_item", ProtoUseItem, {
      target: input === undefined ? undefined
        : input.block ? { $case: "block", block: input.block }
        : { $case: "entity", entity: input.entity },
    });
  },
  /** 返回按给定 ID 增删兴趣方块的动作。 */
  updateInterestingBlocks(input: Partial<ProtoUpdateInterestingBlocks>): Action {
    return pack("update_interesting_blocks", ProtoUpdateInterestingBlocks, ProtoUpdateInterestingBlocks.create(input));
  },
  /** 返回发送指定聊天文本的动作。 */
  sendChat(input: ProtoSendChat): Action {
    return pack("send_chat", ProtoSendChat, input);
  },
  /** 返回等待指定玩家下一条消息的动作。 */
  waitPlayerMessage(input: ProtoWaitPlayerMessage): Action {
    return pack("wait_player_message", ProtoWaitPlayerMessage, input);
  },
  /** 返回死亡后重生的动作。 */
  respawn(): Action {
    return pack("respawn", ProtoRespawn, {});
  },
};
