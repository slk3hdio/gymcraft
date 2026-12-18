from gymcraft.gym.action.components import attack_once_pb2 as _attack_once_pb2
from gymcraft.gym.action.components import break_block_pb2 as _break_block_pb2
from gymcraft.gym.action.components import click_menu_button_pb2 as _click_menu_button_pb2
from gymcraft.gym.action.components import close_menu_pb2 as _close_menu_pb2
from gymcraft.gym.action.components import drop_item_pb2 as _drop_item_pb2
from gymcraft.gym.action.components import jump_pb2 as _jump_pb2
from gymcraft.gym.action.components import look_at_pb2 as _look_at_pb2
from gymcraft.gym.action.components import move_menu_item_pb2 as _move_menu_item_pb2
from gymcraft.gym.action.components import move_to_pb2 as _move_to_pb2
from gymcraft.gym.action.components import noop_pb2 as _noop_pb2
from gymcraft.gym.action.components import open_menu_pb2 as _open_menu_pb2
from gymcraft.gym.action.components import pick_up_item_pb2 as _pick_up_item_pb2
from gymcraft.gym.action.components import respawn_pb2 as _respawn_pb2
from gymcraft.gym.action.components import send_chat_pb2 as _send_chat_pb2
from gymcraft.gym.action.components import set_attack_target_pb2 as _set_attack_target_pb2
from gymcraft.gym.action.components import set_block_pb2 as _set_block_pb2
from gymcraft.gym.action.components import step_move_pb2 as _step_move_pb2
from gymcraft.gym.action.components import swim_to_pb2 as _swim_to_pb2
from gymcraft.gym.action.components import update_interesting_blocks_pb2 as _update_interesting_blocks_pb2
from gymcraft.gym.action.components import use_item_pb2 as _use_item_pb2
from gymcraft.gym.action.components import wait_player_message_pb2 as _wait_player_message_pb2
from google.protobuf import descriptor as _descriptor
from google.protobuf import message as _message
from collections.abc import Mapping as _Mapping
from typing import ClassVar as _ClassVar, Optional as _Optional, Union as _Union

DESCRIPTOR: _descriptor.FileDescriptor

class ProtoMcAction(_message.Message):
    __slots__ = ("move_to", "swim_to", "step_move", "look_at", "set_attack_target", "break_block", "set_block", "attack_once", "noop", "jump", "open_menu", "close_menu", "move_menu_item", "click_menu_button", "pick_up_item", "drop_item", "use_item", "update_interesting_blocks", "send_chat", "wait_player_message", "respawn")
    MOVE_TO_FIELD_NUMBER: _ClassVar[int]
    SWIM_TO_FIELD_NUMBER: _ClassVar[int]
    STEP_MOVE_FIELD_NUMBER: _ClassVar[int]
    LOOK_AT_FIELD_NUMBER: _ClassVar[int]
    SET_ATTACK_TARGET_FIELD_NUMBER: _ClassVar[int]
    BREAK_BLOCK_FIELD_NUMBER: _ClassVar[int]
    SET_BLOCK_FIELD_NUMBER: _ClassVar[int]
    ATTACK_ONCE_FIELD_NUMBER: _ClassVar[int]
    NOOP_FIELD_NUMBER: _ClassVar[int]
    JUMP_FIELD_NUMBER: _ClassVar[int]
    OPEN_MENU_FIELD_NUMBER: _ClassVar[int]
    CLOSE_MENU_FIELD_NUMBER: _ClassVar[int]
    MOVE_MENU_ITEM_FIELD_NUMBER: _ClassVar[int]
    CLICK_MENU_BUTTON_FIELD_NUMBER: _ClassVar[int]
    PICK_UP_ITEM_FIELD_NUMBER: _ClassVar[int]
    DROP_ITEM_FIELD_NUMBER: _ClassVar[int]
    USE_ITEM_FIELD_NUMBER: _ClassVar[int]
    UPDATE_INTERESTING_BLOCKS_FIELD_NUMBER: _ClassVar[int]
    SEND_CHAT_FIELD_NUMBER: _ClassVar[int]
    WAIT_PLAYER_MESSAGE_FIELD_NUMBER: _ClassVar[int]
    RESPAWN_FIELD_NUMBER: _ClassVar[int]
    move_to: _move_to_pb2.ProtoMoveTo
    swim_to: _swim_to_pb2.ProtoSwimTo
    step_move: _step_move_pb2.ProtoStepMove
    look_at: _look_at_pb2.ProtoLookAt
    set_attack_target: _set_attack_target_pb2.ProtoSetAttackTarget
    break_block: _break_block_pb2.ProtoBreakBlock
    set_block: _set_block_pb2.ProtoSetBlock
    attack_once: _attack_once_pb2.ProtoAttackOnce
    noop: _noop_pb2.ProtoNoop
    jump: _jump_pb2.ProtoJump
    open_menu: _open_menu_pb2.ProtoOpenMenu
    close_menu: _close_menu_pb2.ProtoCloseMenu
    move_menu_item: _move_menu_item_pb2.ProtoMoveMenuItem
    click_menu_button: _click_menu_button_pb2.ProtoClickMenuButton
    pick_up_item: _pick_up_item_pb2.ProtoPickUpItem
    drop_item: _drop_item_pb2.ProtoDropItem
    use_item: _use_item_pb2.ProtoUseItem
    update_interesting_blocks: _update_interesting_blocks_pb2.ProtoUpdateInterestingBlocks
    send_chat: _send_chat_pb2.ProtoSendChat
    wait_player_message: _wait_player_message_pb2.ProtoWaitPlayerMessage
    respawn: _respawn_pb2.ProtoRespawn
    def __init__(self, move_to: _Optional[_Union[_move_to_pb2.ProtoMoveTo, _Mapping]] = ..., swim_to: _Optional[_Union[_swim_to_pb2.ProtoSwimTo, _Mapping]] = ..., step_move: _Optional[_Union[_step_move_pb2.ProtoStepMove, _Mapping]] = ..., look_at: _Optional[_Union[_look_at_pb2.ProtoLookAt, _Mapping]] = ..., set_attack_target: _Optional[_Union[_set_attack_target_pb2.ProtoSetAttackTarget, _Mapping]] = ..., break_block: _Optional[_Union[_break_block_pb2.ProtoBreakBlock, _Mapping]] = ..., set_block: _Optional[_Union[_set_block_pb2.ProtoSetBlock, _Mapping]] = ..., attack_once: _Optional[_Union[_attack_once_pb2.ProtoAttackOnce, _Mapping]] = ..., noop: _Optional[_Union[_noop_pb2.ProtoNoop, _Mapping]] = ..., jump: _Optional[_Union[_jump_pb2.ProtoJump, _Mapping]] = ..., open_menu: _Optional[_Union[_open_menu_pb2.ProtoOpenMenu, _Mapping]] = ..., close_menu: _Optional[_Union[_close_menu_pb2.ProtoCloseMenu, _Mapping]] = ..., move_menu_item: _Optional[_Union[_move_menu_item_pb2.ProtoMoveMenuItem, _Mapping]] = ..., click_menu_button: _Optional[_Union[_click_menu_button_pb2.ProtoClickMenuButton, _Mapping]] = ..., pick_up_item: _Optional[_Union[_pick_up_item_pb2.ProtoPickUpItem, _Mapping]] = ..., drop_item: _Optional[_Union[_drop_item_pb2.ProtoDropItem, _Mapping]] = ..., use_item: _Optional[_Union[_use_item_pb2.ProtoUseItem, _Mapping]] = ..., update_interesting_blocks: _Optional[_Union[_update_interesting_blocks_pb2.ProtoUpdateInterestingBlocks, _Mapping]] = ..., send_chat: _Optional[_Union[_send_chat_pb2.ProtoSendChat, _Mapping]] = ..., wait_player_message: _Optional[_Union[_wait_player_message_pb2.ProtoWaitPlayerMessage, _Mapping]] = ..., respawn: _Optional[_Union[_respawn_pb2.ProtoRespawn, _Mapping]] = ...) -> None: ...
