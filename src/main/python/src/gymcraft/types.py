"""组件注册 ID 供空间和 DSL 使用，动作及观测直接采用生成的协议类型。"""

from collections.abc import Sequence
from typing import Final, NotRequired, TypedDict

from gymcraft.gym.action.action_pb2 import ProtoMcAction as Action
from gymcraft.gym.observation.observation_pb2 import ProtoMcObservation as Observation


# ── 动作组件注册 id（完整注册 ID，含 `gymcraft:` 命名空间）────────────────────
ACTION_STEP_MOVE: Final = "gymcraft:step_move"
ACTION_LOOK_AT: Final = "gymcraft:look_at"
ACTION_MOVE_TO: Final = "gymcraft:move_to"
ACTION_SWIM_TO: Final = "gymcraft:swim_to"
ACTION_SET_ATTACK_TARGET: Final = "gymcraft:set_attack_target"
ACTION_ATTACK_ONCE: Final = "gymcraft:attack_once"
ACTION_NOOP: Final = "gymcraft:noop"
ACTION_JUMP: Final = "gymcraft:jump"
ACTION_BREAK_BLOCK: Final = "gymcraft:break_block"
ACTION_SET_BLOCK: Final = "gymcraft:set_block"
ACTION_OPEN_MENU: Final = "gymcraft:open_menu"
ACTION_CLOSE_MENU: Final = "gymcraft:close_menu"
ACTION_MOVE_MENU_ITEM: Final = "gymcraft:move_menu_item"
ACTION_CLICK_MENU_BUTTON: Final = "gymcraft:click_menu_button"
ACTION_PICK_UP_ITEM: Final = "gymcraft:pick_up_item"
ACTION_DROP_ITEM: Final = "gymcraft:drop_item"
ACTION_USE_ITEM: Final = "gymcraft:use_item"
ACTION_UPDATE_INTERESTING_BLOCKS: Final = "gymcraft:update_interesting_blocks"
ACTION_SEND_CHAT: Final = "gymcraft:send_chat"
ACTION_RESPAWN: Final = "gymcraft:respawn"
ACTION_WAIT_PLAYER_MESSAGE: Final = "gymcraft:wait_player_message"

# ── 观测组件注册 id（完整注册 ID，含 `gymcraft:` 命名空间）────────────────────
OBS_SELF: Final = "gymcraft:self"
OBS_WORLD: Final = "gymcraft:world"
OBS_NEARBY_ENTITIES: Final = "gymcraft:nearby_entities"
OBS_NEARBY_BLOCKS: Final = "gymcraft:nearby_blocks"
OBS_MENU: Final = "gymcraft:menu"
OBS_NEARBY_ITEMS: Final = "gymcraft:nearby_items"
OBS_INTERESTING_BLOCKS: Final = "gymcraft:interesting_blocks"
OBS_CHAT: Final = "gymcraft:chat"
OBS_HEALTH_LOG: Final = "gymcraft:health_log"

# header 派生的虚拟观测字段：上批动作的逐条反馈，不属于任何观测组件。
LAST_ACTIONS_FIELD: Final = "last_actions"

# ActionBatch dict 中的 step 共享超时键（秒，<= 0 表示不限制）。
TIMEOUT_SECONDS: Final = "timeout_seconds"


class ActionBatch(TypedDict):
    """表示一次 step 中按输入顺序执行的动作批次。"""

    actions: list[Action]
    timeout_seconds: NotRequired[float]


# 单动作和序列使用默认超时，批次字典可携带共享超时。
StepInput = Action | Sequence[Action] | ActionBatch
