from __future__ import annotations

from collections.abc import Mapping
from contextlib import suppress
from typing import Any, Tuple

import grpc
import gymnasium as gym
from google.protobuf import message
from google.protobuf.json_format import MessageToDict, ParseDict

from gymcraft.config import DEFAULT_ADDRESS, GymCraftConfig
from gymcraft.gym.action.action_pb2 import ProtoMcAction
from gymcraft.gym.observation.observation_pb2 import ProtoMcObservation
from gymcraft.gym.rpc.env_service_pb2 import (
    CloseSessionRequest,
    ConnectRequest,
    TYPED_COMPONENTS,
    ListEnvironmentsRequest,
    ListEnvironmentsResponse,
    ResetRequest,
    ResetResponse,
    StepRequest,
    StepResponse,
)
from gymcraft.gym.rpc.env_service_pb2_grpc import GymEnvServiceStub
from gymcraft.gym.space.space_spec_pb2 import ProtoComponentSpaceSet
from gymcraft.types import (
    StepInput,
    ActionBatch,
    Observation,
    TIMEOUT_SECONDS,
)

def _resolve_connection(
    config: GymCraftConfig | str,
    entity_uuid: str | None,
    address: str | None,
) -> tuple[str, str]:
    """解析同步与异步客户端共用的实体 UUID 和 gRPC 地址。

    参数:
        config: 环境配置，或旧签名中的实体 UUID 字符串。
        entity_uuid: 配置模式下的 UUID 覆盖，或旧签名中的第二个位置地址。
        address: 显式 gRPC 地址。
    返回:
        非空实体 UUID 与地址二元组。
    """
    if isinstance(config, str):
        # 兼容旧签名 GymCraftEnv(entity_uuid, address)：第一个位置参数是 UUID，
        # 第二个位置参数在旧签名中是 address；新签名请用关键字传 entity_uuid。
        if entity_uuid is not None:
            if address is not None:
                raise TypeError("旧签名的第二个位置参数与 address 不能同时提供")
            resolved_uuid: str | None = config
            resolved_address = entity_uuid
        else:
            resolved_uuid = config
            resolved_address = address or DEFAULT_ADDRESS
    else:
        resolved_uuid = entity_uuid if entity_uuid is not None else config.environment.entity_uuid
        resolved_address = address if address is not None else config.environment.address
    if resolved_uuid is None or not resolved_uuid.strip():
        raise ValueError("未提供 entity_uuid：请传入参数或配置 environment.entity_uuid")
    if not resolved_address.strip():
        raise ValueError("未提供 address：请传入参数或配置 environment.address")
    return resolved_uuid, resolved_address


# Gymnasium 式 gRPC 客户端：连接已存在的环境并转发 reset/step。
class GymCraftEnv(gym.Env[Any, Any]):
    metadata = {"render_modes": []}

    def __init__(
        self,
        config: GymCraftConfig | str,
        entity_uuid: str | None = None,
        *,
        address: str | None = None,
    ) -> None:
        """连接配置指定的实体环境。

        参数:
            config: 环境配置；也兼容旧写法直接传实体 UUID 字符串。
            entity_uuid: 环境配置模式下为实体 UUID 覆盖；字符串模式下第二个位置参数
                按旧签名解释为 address。
            address: 可选 gRPC 地址，优先于配置中的 ``environment.address``。
        抛出:
            ValueError: 参数与配置都没有提供非空实体 UUID 或地址。
            TypeError: 旧签名的第二个位置参数与 ``address`` 同时提供。
        """
        resolved_uuid, resolved_address = _resolve_connection(config, entity_uuid, address)
        self.entity_uuid = resolved_uuid
        self.address = resolved_address
        self.channel = grpc.insecure_channel(resolved_address)
        self.stub = GymEnvServiceStub(self.channel)

        try:
            response = self.stub.Connect(ConnectRequest(entity_uuid=resolved_uuid, protocol_version=TYPED_COMPONENTS))
            if response.protocol_version != TYPED_COMPONENTS:
                # 旧服务端可能已经创建会话，释放后再报告版本不兼容。
                if response.session_id:
                    with suppress(grpc.RpcError):
                        self.stub.CloseSession(CloseSessionRequest(session_id=response.session_id))
                raise RuntimeError("GymCraft 协议版本不匹配，请同步更新服务端和客户端")
        except BaseException:
            self.channel.close()
            raise
        self.session_id = response.session_id
        self.entity_uuid = response.entity_uuid
        self.remote_metadata = MessageToDict(response.metadata)
        # 动作/观测空间为结构化 proto 消息（ProtoComponentSpaceSet），按组件声明顺序排列。
        self.action_space_spec: ProtoComponentSpaceSet = response.action_space
        self.observation_space_spec: ProtoComponentSpaceSet = response.observation_space

    # info 以 protobuf Struct 传输，客户端直接解包为 dict（gymnasium 约定）。
    def reset(self, *, seed: int | None = None, options: Mapping[str, Any] | None = None) -> Tuple[Observation, dict[str, Any]]:
        super().reset(seed=seed)
        request = ResetRequest(session_id=self.session_id)
        if seed is not None:
            request.seed = seed
        ParseDict(dict(options or {}), request.options)

        response = self.stub.Reset(request)
        assert isinstance(response, ResetResponse)
        return unpack_observation(response.observation), MessageToDict(response.info)

    # info 以 protobuf Struct 传输，客户端直接解包为 dict（gymnasium 约定）。
    def step(self, action: StepInput) -> Tuple[Observation, float, bool, bool, dict[str, Any]]:
        """提交单动作、动作序列或带共享超时的批次，返回观测与本步结果。"""
        request = make_step_request(self.session_id, action)
        response = self.stub.Step(request)
        assert isinstance(response, StepResponse)
        return (
            unpack_observation(response.observation),
            response.reward,
            response.terminated,
            response.truncated,
            MessageToDict(response.info),
        )

    def close(self) -> None:
        session_id = getattr(self, "session_id", None)
        if session_id:
            self.stub.CloseSession(CloseSessionRequest(session_id=session_id))
            self.session_id = ""
        self.channel.close()


def _unpack_environments(response: ListEnvironmentsResponse) -> list[dict[str, Any]]:
    """把环境列表响应转换为按实体 UUID 排序的字典列表。"""
    return sorted(
        (
            {
                "entity_uuid": env.entity_uuid,
                "env_type": env.env_type,
                "connected": env.connected,
            }
            for env in response.environments
        ),
        key=lambda item: item["entity_uuid"],
    )


def list_environments(address: str = DEFAULT_ADDRESS) -> list[dict[str, Any]]:
    """列出服务端当前所有已注册环境。

    返回按 ``entity_uuid`` 排序的列表，每项含 ``entity_uuid``（可直接用于
    构造 :class:`GymCraftEnv`）、``env_type`` 与 ``connected``（是否已被活跃
    会话占用，占用时 Connect 会返回 ``ALREADY_EXISTS``）。独立于任何环境会话，
    只临时建立 channel。
    """
    channel = grpc.insecure_channel(address)
    try:
        response = GymEnvServiceStub(channel).ListEnvironments(ListEnvironmentsRequest())
        return _unpack_environments(response)
    finally:
        channel.close()


def make_action(component_id: str, payload: message.Message) -> ProtoMcAction:
    """根据完整注册 ID 和参数消息生成单动作，拒绝未知 ID 或类型错配。"""
    namespace, _, name = component_id.partition(":")
    field = ProtoMcAction.DESCRIPTOR.fields_by_name.get(name)
    if namespace != "gymcraft" or field is None or field.containing_oneof is None:
        raise ValueError(f"未知动作组件 {component_id!r}")
    if field.message_type is not payload.DESCRIPTOR:
        raise TypeError(f"动作组件 {component_id!r} 与消息 {payload.DESCRIPTOR.full_name} 不匹配")
    action = ProtoMcAction()
    getattr(action, name).CopyFrom(payload)
    return action


def single_action(component_id: str, payload: message.Message, timeout_seconds: float = 0.0) -> ActionBatch:
    """用完整注册 ID、消息和可选超时构造单项批次。"""
    return {TIMEOUT_SECONDS: timeout_seconds, "actions": [make_action(component_id, payload)]}


def make_step_request(session_id: str, batch: StepInput) -> StepRequest:
    """将会话 ID 与单动作、序列或批次转换为有序请求，保留空列表的 noop 语义。"""
    timeout = 0.0
    if isinstance(batch, dict):
        actions = batch["actions"]
        timeout = batch.get(TIMEOUT_SECONDS, 0.0)
    elif isinstance(batch, ProtoMcAction):
        actions = [batch]
    else:
        actions = list(batch)
    if any(action.WhichOneof("kind") is None for action in actions):
        raise ValueError("每个动作必须选择一个组件")
    return StepRequest(session_id=session_id, actions=actions, timeout_seconds=timeout)


def unpack_observation(raw_observation: ProtoMcObservation) -> Observation:
    """校验观测头后直接返回原消息，未启用的组件保留缺席状态。"""
    if not raw_observation.HasField("header"):
        raise ValueError("服务端未返回观测头")
    return raw_observation
