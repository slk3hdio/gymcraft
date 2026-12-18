"""验证 GymCraftEnv 构造函数对配置对象的解析。"""

from __future__ import annotations

import unittest
from typing import Any
from unittest.mock import patch

from gymcraft.client import GymCraftEnv
from gymcraft.config import EnvironmentConfig, GymCraftConfig
from gymcraft.gym.rpc.env_service_pb2 import ConnectResponse


# 假 channel：只记录 close，避免真正建立 gRPC 连接。
class _FakeChannel:
    """记录 close 调用的假 gRPC channel。"""

    def __init__(self) -> None:
        self.closed = False

    def close(self) -> None:
        """标记 channel 已关闭。"""
        self.closed = True


# 假 stub：记录 Connect 请求并返回最小可用响应。
class _FakeStub:
    """记录 Connect 请求的假 GymEnvServiceStub。"""

    instances: list[_FakeStub] = []

    def __init__(self, channel: _FakeChannel) -> None:
        self.channel = channel
        self.connect_request: Any = None
        self.closed = False
        _FakeStub.instances.append(self)

    def Connect(self, request: Any) -> ConnectResponse:
        """返回带 session/entity 的最小响应。"""
        self.connect_request = request
        return ConnectResponse(protocol_version=request.protocol_version, session_id="session", entity_uuid=request.entity_uuid)

    def CloseSession(self, request: Any) -> None:
        """记录会话关闭。"""
        self.closed = True


# GymCraftEnv 构造测试：配置、显式覆盖与旧签名。
class GymCraftEnvConfigTests(unittest.TestCase):
    """连接参数应优先取显式参数，其次取配置对象。"""

    def setUp(self) -> None:
        """清空假 stub 实例记录。"""
        _FakeStub.instances.clear()

    def _make(
        self, config: GymCraftConfig | str, *args: Any, **kwargs: Any
    ) -> tuple[GymCraftEnv, _FakeChannel, _FakeStub]:
        """用假 channel/stub 构造 GymCraftEnv，返回环境与记录对象。"""
        channel = _FakeChannel()
        with patch("gymcraft.client.grpc.insecure_channel", return_value=channel), patch(
            "gymcraft.client.GymEnvServiceStub", _FakeStub
        ):
            env = GymCraftEnv(config, *args, **kwargs)
        return env, channel, _FakeStub.instances[-1]

    def test_legacy_connection_releases_session(self) -> None:
        """旧服务端忽略协议版本时，客户端须主动释放会话与通道。"""
        with patch.object(_FakeStub, "Connect", return_value=ConnectResponse(session_id="legacy")):
            with self.assertRaisesRegex(RuntimeError, "协议版本"):
                self._make("uuid")
        self.assertTrue(_FakeStub.instances[-1].closed)
        self.assertTrue(_FakeStub.instances[-1].channel.closed)

    def test_config_supplies_entity_uuid_and_address(self) -> None:
        """配置对象同时提供实体 UUID 与 gRPC 地址。"""
        config = GymCraftConfig(
            environment=EnvironmentConfig(address="config:1", entity_uuid="config-uuid")
        )

        env, _, stub = self._make(config)

        self.assertEqual("config-uuid", env.entity_uuid)
        self.assertEqual("config:1", env.address)
        self.assertEqual("config-uuid", stub.connect_request.entity_uuid)

    def test_explicit_arguments_override_config(self) -> None:
        """显式 entity_uuid/address 优先于配置。"""
        config = GymCraftConfig(
            environment=EnvironmentConfig(address="config:1", entity_uuid="config-uuid")
        )

        env, _, stub = self._make(config, entity_uuid="override-uuid", address="override:2")

        self.assertEqual("override-uuid", env.entity_uuid)
        self.assertEqual("override:2", env.address)
        self.assertEqual("override-uuid", stub.connect_request.entity_uuid)

    def test_legacy_string_argument_still_works(self) -> None:
        """旧签名 GymCraftEnv(entity_uuid, address=...) 保持可用。"""
        env, _, stub = self._make("legacy-uuid", address="legacy:3")

        self.assertEqual("legacy-uuid", env.entity_uuid)
        self.assertEqual("legacy:3", env.address)
        self.assertEqual("legacy-uuid", stub.connect_request.entity_uuid)

    def test_legacy_positional_address_still_works(self) -> None:
        """旧签名的第二个位置参数仍按 address 解释。"""
        env, _, stub = self._make("legacy-uuid", "legacy:4")

        self.assertEqual("legacy-uuid", env.entity_uuid)
        self.assertEqual("legacy:4", env.address)
        self.assertEqual("legacy-uuid", stub.connect_request.entity_uuid)

    def test_missing_entity_uuid_raises(self) -> None:
        """配置与参数都没有实体 UUID 时抛 ValueError。"""
        with self.assertRaisesRegex(ValueError, "entity_uuid"):
            self._make(GymCraftConfig())

    def test_close_releases_session_and_channel(self) -> None:
        """close 同时关闭会话与 channel。"""
        config = GymCraftConfig(environment=EnvironmentConfig(entity_uuid="u"))

        env, channel, stub = self._make(config)
        env.close()

        self.assertTrue(stub.closed)
        self.assertTrue(channel.closed)


if __name__ == "__main__":
    unittest.main()
