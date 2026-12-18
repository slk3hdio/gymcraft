import assert from "node:assert/strict";
import test from "node:test";
import { actions } from "../dist/index.js";
import { unpackObservation } from "../dist/observations.js";
import { ProtoObservationHeader } from "../dist/generated/gymcraft/gym/observation/observation.js";

const block = { x: -2, y: 64, z: 8 };
const entity = { entityId: 13 };
const sessionId = (1n << 64n) - 1n;
const gameTick = (1n << 63n) - 1n;
const moves = [{ sourceSlotId: 1, targetSlotId: 3, count: 2, repeat: 4 }];

// 每行记录协议 ID、公开方法、输入和可选的预期协议消息。
const cases = [
  ["move_to", "moveTo", block],
  ["swim_to", "swimTo", { ...block, stopDistance: 1.25 }],
  ["step_move", "stepMove", { forward: 1, strafeRight: -0.5, yawDelta: 2, jump: true }],
  ["look_at", "lookAt", { block }, { target: { $case: "block", block } }],
  ["look_at", "lookAt", { entity }, { target: { $case: "entity", entity } }],
  ["look_at", "lookAt", { slot: { slotId: 0 } }, { target: { $case: "slot", slot: { slotId: 0 } } }],
  ["set_attack_target", "setAttackTarget", { targetEntityId: 7 }],
  ["break_block", "breakBlock", block],
  ["set_block", "setBlock", { ...block, block: "minecraft:stone" }],
  ["attack_once", "attackOnce", { targetEntityId: 3 }],
  ["noop", "noop"],
  ["jump", "jump"],
  ["open_menu", "openMenu", { self: {} }, { target: { $case: "self", self: {} } }],
  ["open_menu", "openMenu", { entity }, { target: { $case: "entity", entity } }],
  ["open_menu", "openMenu", { block }, { target: { $case: "block", block } }],
  ["close_menu", "closeMenu", { sessionId }],
  ["move_menu_item", "moveMenuItem", { sessionId, moves }],
  ["click_menu_button", "clickMenuButton", { sessionId, buttonId: 3 }],
  ["pick_up_item", "pickUpItem", entity],
  ["drop_item", "dropItem", { slotId: 3, count: 2 }],
  ["use_item", "useItem"],
  ["use_item", "useItem", { entity }, { target: { $case: "entity", entity } }],
  ["use_item", "useItem", { block }, { target: { $case: "block", block } }],
  ["update_interesting_blocks", "updateInterestingBlocks", { addBlockIds: ["minecraft:stone"] }],
  ["send_chat", "sendChat", { message: "你好" }],
  ["wait_player_message", "waitPlayerMessage", { playerName: "Steve" }],
  ["respawn", "respawn"],
];

/** 验证全部工厂发出的 Any 类型、注册 ID 和反序列化结果。 */
test("21 个动作及所有 oneof 分支", async () => {
  assert.equal(new Set(cases.map(row => row[0])).size, 21);
  assert.deepEqual(new Set(Object.keys(actions)), new Set(cases.map(row => row[1])));
  for (const [id, method, input, expected = input] of cases) {
    const module = await import(`../dist/generated/gymcraft/gym/action/components/${id}.js`);
    const codec = module["Proto" + method[0].toUpperCase() + method.slice(1)];
    const { componentId, payload } = actions[method](input);
    assert.equal(componentId, "gymcraft:" + id);
    assert.equal(payload.typeUrl, "type.googleapis.com/" + codec.$type);
    assert.deepEqual(codec.decode(payload.value), codec.create(expected), id);
  }
});

/** JS 调用时也要拒绝空目标、非法分支及多个目标。 */
test("JS 目标互斥", () => {
  assert.throws(() => actions.lookAt({ block, entity }), TypeError);
  assert.throws(() => actions.openMenu({}), TypeError);
  assert.throws(() => actions.useItem({ slot: { slotId: 1 } }), TypeError);
});

const header = ProtoObservationHeader.create({ gameTick });
const observations = [
  ["self", "self", "ProtoSelfState", { name: "测试", maxHealth: 20 }],
  ["world", "world", "ProtoWorldState", { dayTime: gameTick }],
  ["nearby_entities", "nearbyEntities", "ProtoNearbyEntities", { entities: [{ ...entity, name: "玩家" }] }],
  ["nearby_blocks", "nearbyBlocks", "ProtoNearbyBlocks", { blocks: [block] }],
  ["nearby_items", "nearbyItems", "ProtoNearbyItems", { items: [entity] }],
  ["menu", "menu", "ProtoMenuObservation", { open: true, sessionId }],
  ["interesting_blocks", "interestingBlocks", "ProtoInterestingBlocks", { blocks: [block] }],
  ["chat", "chat", "ProtoRecentChat", { messages: [{ gameTick, content: "测试" }] }],
  ["health_log", "healthLog", "ProtoHealthLog", { damageRecords: [{ gameTick, sourceEntityName: "玩家" }] }],
];

/** 同时解包全部组件，保留大整数和新增的实体名字段。 */
test("9 个观测组件完整往返", async () => {
  const components = {};
  const expected = { header };
  for (const [id, key, name, input] of observations) {
    const module = await import(`../dist/generated/gymcraft/gym/observation/components/${id}.js`);
    const codec = module[name];
    expected[key] = codec.create(input);
    components["gymcraft:" + id] = {
      typeUrl: "type.googleapis.com/" + codec.$type,
      value: codec.encode(expected[key]).finish(),
    };
  }
  assert.deepEqual(unpackObservation({ header, components }), expected);
});

/** 未挂载的组件保持缺席，拒绝缺失头部、未知组件和类型错配。 */
test("观测缺席与协议错误", () => {
  const wrong = { typeUrl: "type.googleapis.com/gymcraft.gym.observation.ProtoWorldState", value: new Uint8Array() };
  assert.deepEqual(unpackObservation({ header, components: {} }), { header });
  assert.throws(() => unpackObservation({ components: {} }), /观测头/);
  assert.throws(() => unpackObservation({ header, components: { unknown: wrong } }), /未识别/);
  assert.throws(() => unpackObservation({ header, components: { "gymcraft:self": wrong } }), /类型不匹配/);
});
