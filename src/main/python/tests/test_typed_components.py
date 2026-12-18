"""固定组件协议的公开 Python 接口与序列化契约。"""

import unittest

from gymcraft import Action, Observation, make_action, make_step_request, unpack_observation
from gymcraft.gym.action.components.jump_pb2 import ProtoJump
from gymcraft.gym.action.components.noop_pb2 import ProtoNoop
from gymcraft.gym.observation.observation_pb2 import ProtoObservationHeader
from gymcraft.gym.rpc.env_service_pb2 import StepRequest


class TypedComponentTests(unittest.TestCase):
    """验证动作分支、消息存在性及注册 ID 与字段的绑定。"""

    def test_single_and_sequence(self) -> None:
        """空消息动作和重复动作在序列化后仍保留分支及顺序。"""
        jump = Action(jump=ProtoJump())
        self.assertEqual([jump], list(make_step_request("session", jump).actions))
        request = make_step_request("session", [jump, Action(noop=ProtoNoop()), jump])
        decoded = StepRequest.FromString(request.SerializeToString())
        self.assertEqual(["jump", "noop", "jump"], [a.WhichOneof("kind") for a in decoded.actions])
        self.assertEqual([], list(make_step_request("session", []).actions))

    def test_invalid_actions(self) -> None:
        """拒绝空分支、其他命名空间和错误的参数类型。"""
        with self.assertRaises(ValueError):
            make_step_request("session", [Action()])
        with self.assertRaises(ValueError):
            make_action("other:jump", ProtoJump())
        with self.assertRaises(TypeError):
            make_action("gymcraft:jump", ProtoNoop())

    def test_observation_presence(self) -> None:
        """区分空观测组件与未采样组件，缺失观测头时报告协议错误。"""
        obs = Observation(header=ProtoObservationHeader(schema_version=2))
        obs.chat.SetInParent()
        result = unpack_observation(Observation.FromString(obs.SerializeToString()))
        self.assertTrue(result.HasField("chat"))
        self.assertFalse(result.HasField("self"))
        self.assertEqual(0, len(result.chat.messages))
        with self.assertRaises(ValueError):
            unpack_observation(Observation())
