from gymcraft.gym.observation.components import chat_pb2 as _chat_pb2
from gymcraft.gym.observation.components import health_log_pb2 as _health_log_pb2
from gymcraft.gym.observation.components import interesting_blocks_pb2 as _interesting_blocks_pb2
from gymcraft.gym.observation.components import menu_pb2 as _menu_pb2
from gymcraft.gym.observation.components import nearby_blocks_pb2 as _nearby_blocks_pb2
from gymcraft.gym.observation.components import nearby_entities_pb2 as _nearby_entities_pb2
from gymcraft.gym.observation.components import nearby_items_pb2 as _nearby_items_pb2
from gymcraft.gym.observation.components import self_pb2 as _self_pb2
from gymcraft.gym.observation.components import world_pb2 as _world_pb2
from google.protobuf.internal import containers as _containers
from google.protobuf import descriptor as _descriptor
from google.protobuf import message as _message
from collections.abc import Iterable as _Iterable, Mapping as _Mapping
from typing import ClassVar as _ClassVar, Optional as _Optional, Union as _Union

DESCRIPTOR: _descriptor.FileDescriptor

class ProtoActionFeedback(_message.Message):
    __slots__ = ("index", "component_id", "status", "description")
    INDEX_FIELD_NUMBER: _ClassVar[int]
    COMPONENT_ID_FIELD_NUMBER: _ClassVar[int]
    STATUS_FIELD_NUMBER: _ClassVar[int]
    DESCRIPTION_FIELD_NUMBER: _ClassVar[int]
    index: int
    component_id: str
    status: str
    description: str
    def __init__(self, index: _Optional[int] = ..., component_id: _Optional[str] = ..., status: _Optional[str] = ..., description: _Optional[str] = ...) -> None: ...

class ProtoObservationHeader(_message.Message):
    __slots__ = ("schema_version", "game_tick", "agent_id", "last_action_status", "last_action_description", "last_actions")
    SCHEMA_VERSION_FIELD_NUMBER: _ClassVar[int]
    GAME_TICK_FIELD_NUMBER: _ClassVar[int]
    AGENT_ID_FIELD_NUMBER: _ClassVar[int]
    LAST_ACTION_STATUS_FIELD_NUMBER: _ClassVar[int]
    LAST_ACTION_DESCRIPTION_FIELD_NUMBER: _ClassVar[int]
    LAST_ACTIONS_FIELD_NUMBER: _ClassVar[int]
    schema_version: int
    game_tick: int
    agent_id: str
    last_action_status: str
    last_action_description: str
    last_actions: _containers.RepeatedCompositeFieldContainer[ProtoActionFeedback]
    def __init__(self, schema_version: _Optional[int] = ..., game_tick: _Optional[int] = ..., agent_id: _Optional[str] = ..., last_action_status: _Optional[str] = ..., last_action_description: _Optional[str] = ..., last_actions: _Optional[_Iterable[_Union[ProtoActionFeedback, _Mapping]]] = ...) -> None: ...

class ProtoMcObservation(_message.Message):
    __slots__ = ("header", "self", "nearby_entities", "nearby_blocks", "interesting_blocks", "world", "menu", "nearby_items", "chat", "health_log")
    HEADER_FIELD_NUMBER: _ClassVar[int]
    SELF_FIELD_NUMBER: _ClassVar[int]
    NEARBY_ENTITIES_FIELD_NUMBER: _ClassVar[int]
    NEARBY_BLOCKS_FIELD_NUMBER: _ClassVar[int]
    INTERESTING_BLOCKS_FIELD_NUMBER: _ClassVar[int]
    WORLD_FIELD_NUMBER: _ClassVar[int]
    MENU_FIELD_NUMBER: _ClassVar[int]
    NEARBY_ITEMS_FIELD_NUMBER: _ClassVar[int]
    CHAT_FIELD_NUMBER: _ClassVar[int]
    HEALTH_LOG_FIELD_NUMBER: _ClassVar[int]
    header: ProtoObservationHeader
    self: _self_pb2.ProtoSelfState
    nearby_entities: _nearby_entities_pb2.ProtoNearbyEntities
    nearby_blocks: _nearby_blocks_pb2.ProtoNearbyBlocks
    interesting_blocks: _interesting_blocks_pb2.ProtoInterestingBlocks
    world: _world_pb2.ProtoWorldState
    menu: _menu_pb2.ProtoMenuObservation
    nearby_items: _nearby_items_pb2.ProtoNearbyItems
    chat: _chat_pb2.ProtoRecentChat
    health_log: _health_log_pb2.ProtoHealthLog
    def __init__(self_, header: _Optional[_Union[ProtoObservationHeader, _Mapping]] = ..., self: _Optional[_Union[_self_pb2.ProtoSelfState, _Mapping]] = ..., nearby_entities: _Optional[_Union[_nearby_entities_pb2.ProtoNearbyEntities, _Mapping]] = ..., nearby_blocks: _Optional[_Union[_nearby_blocks_pb2.ProtoNearbyBlocks, _Mapping]] = ..., interesting_blocks: _Optional[_Union[_interesting_blocks_pb2.ProtoInterestingBlocks, _Mapping]] = ..., world: _Optional[_Union[_world_pb2.ProtoWorldState, _Mapping]] = ..., menu: _Optional[_Union[_menu_pb2.ProtoMenuObservation, _Mapping]] = ..., nearby_items: _Optional[_Union[_nearby_items_pb2.ProtoNearbyItems, _Mapping]] = ..., chat: _Optional[_Union[_chat_pb2.ProtoRecentChat, _Mapping]] = ..., health_log: _Optional[_Union[_health_log_pb2.ProtoHealthLog, _Mapping]] = ...) -> None: ...
