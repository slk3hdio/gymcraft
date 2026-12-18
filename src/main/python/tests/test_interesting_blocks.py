"""感兴趣方块动作打包与观测解包测试。"""

from gymcraft.client import make_action, unpack_observation
from gymcraft.gym.action.components.update_interesting_blocks_pb2 import (
    ProtoUpdateInterestingBlocks,
)
from gymcraft.gym.observation.common.block_view_pb2 import ProtoBlockView
from gymcraft.gym.observation.components.interesting_blocks_pb2 import (
    ProtoInterestingBlocks,
)
from gymcraft.gym.observation.observation_pb2 import ProtoMcObservation, ProtoObservationHeader
from gymcraft.types import (
    ACTION_UPDATE_INTERESTING_BLOCKS,
)


def test_make_update_interesting_blocks_action() -> None:
    """验证批量增删消息按公开组件 ID 打包到 wire 动作。"""
    payload = ProtoUpdateInterestingBlocks(
        add_block_ids=["minecraft:diamond_ore"],
        remove_block_ids=["minecraft:stone"],
    )
    action = make_action(ACTION_UPDATE_INTERESTING_BLOCKS, payload)
    assert action.WhichOneof("kind") == "update_interesting_blocks"
    unpacked = action.update_interesting_blocks
    assert list(unpacked.add_block_ids) == ["minecraft:diamond_ore"]
    assert list(unpacked.remove_block_ids) == ["minecraft:stone"]


def test_unpack_interesting_blocks_observation() -> None:
    """验证客户端将感兴趣方块观测读取为带类型、坐标和距离的结果。"""
    payload = ProtoInterestingBlocks(
        blocks=[ProtoBlockView(x=1, y=64, z=-2, block_id="minecraft:diamond_ore", distance=3.0)]
    )
    raw = ProtoMcObservation(header=ProtoObservationHeader(), interesting_blocks=payload)
    observation = unpack_observation(ProtoMcObservation.FromString(raw.SerializeToString()))
    result = observation.interesting_blocks
    assert result.blocks[0].block_id == "minecraft:diamond_ore"
    assert (result.blocks[0].x, result.blocks[0].y, result.blocks[0].z) == (1, 64, -2)
