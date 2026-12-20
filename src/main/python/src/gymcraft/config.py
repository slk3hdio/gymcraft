"""GymCraft 的连接和重置配置。仅加载环境文件，reset.options 由服务端校验。"""

from __future__ import annotations

import copy
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any

from gymcraft import _toml

# 默认 gRPC 地址；与 GymCraftEnv 构造器默认值保持一致。
DEFAULT_ADDRESS = "localhost:50051"
# 环境配置与 LLM 配置共用运行目录下的 .gymcraft 目录。
DEFAULT_ENVIRONMENT_CONFIG_PATH = _toml.DEFAULT_CONFIG_DIR / "environment.toml"
# 自动创建的环境配置只写内置默认值，实体 UUID 留待用户填写。
ENVIRONMENT_CONFIG_TEMPLATE = """\
# GymCraft 环境配置。

[environment]
address = \"localhost:50051\"
# entity_uuid = \"00000000-0000-0000-0000-000000000000\"

[reset]
# seed = 0

[reset.options]
# disable_vanilla_ai = true
"""
_ENVIRONMENT_ROOT_KEYS = frozenset({"environment", "reset"})


# gRPC 连接目标：对应配置文件的 ``[environment]`` 分区。
@dataclass(frozen=True)
class EnvironmentConfig:
    """GymCraftEnv 的连接参数；``entity_uuid`` 可由调用方运行时覆盖。"""

    address: str = DEFAULT_ADDRESS
    entity_uuid: str | None = None


# reset 参数：对应配置文件的 ``[reset]`` 分区。
@dataclass(frozen=True)
class ResetConfig:
    """``env.reset`` 的可选 seed 与开放透传的 options 表。"""

    seed: int | None = None
    options: dict[str, Any] = field(default_factory=dict)


# 环境客户端所需的连接参数和重置选项。
@dataclass(frozen=True)
class GymCraftConfig:
    """保存环境配置，调用方通过 reset_options 获取独立副本。"""

    environment: EnvironmentConfig = field(default_factory=EnvironmentConfig)
    reset: ResetConfig = field(default_factory=ResetConfig)

    # 严格解析给定文件为环境配置，文件不存在时向调用方报告。
    @classmethod
    def load(cls, path: str | Path) -> GymCraftConfig:
        """从环境专用 TOML 文件加载配置。

        参数:
            path: 以 environment/reset 为顶层键的 TOML 文件。
        返回:
            解析并校验后的环境配置对象；空文件等价于全默认环境配置。
        """
        data = _toml.read_toml(path)
        try:
            _toml.reject_unknown(data, _ENVIRONMENT_ROOT_KEYS, "<root>")
            return cls(
                environment=_parse_environment(data.get("environment")),
                reset=_parse_reset(data.get("reset")),
            )
        except ValueError as exc:
            raise ValueError(f"配置文件 {Path(path)} 校验失败: {exc}") from exc

    # 为每次重置生成独立的嵌套选项副本。
    def reset_options(self) -> dict[str, Any]:
        """返回 reset options 的深拷贝；调用方合并键不会污染配置对象。"""
        return copy.deepcopy(self.reset.options)


# 按需创建路径对应的模板并加载环境配置。
def load_environment_config(path: str | Path | None = None) -> GymCraftConfig:
    """加载环境配置；目标文件不存在时先写入默认模板。

    参数:
        path: 可选环境配置路径，缺省为运行目录下的 ``.gymcraft/environment.toml``。
    返回:
        环境配置对象。
    """
    config_path = _toml.ensure_config_file(
        DEFAULT_ENVIRONMENT_CONFIG_PATH if path is None else Path(path),
        ENVIRONMENT_CONFIG_TEMPLATE,
    )
    return GymCraftConfig.load(config_path)


# 从连接分区解析可选实体和非空地址。
def _parse_environment(raw: Any) -> EnvironmentConfig:
    """解析 ``[environment]`` 分区（省略或空表时返回默认连接参数）。"""
    data = _toml.table_or_empty(raw, "environment")
    _toml.reject_unknown(data, {"address", "entity_uuid"}, "environment")
    address = _toml.string(data, "address", "environment", DEFAULT_ADDRESS)
    if not address.strip():
        raise ValueError("配置项 environment.address 必须是非空字符串")
    entity_uuid = _toml.optional_string(data, "entity_uuid", "environment")
    if entity_uuid is not None and not entity_uuid.strip():
        raise ValueError("配置项 environment.entity_uuid 不能是空字符串")
    return EnvironmentConfig(address=address, entity_uuid=entity_uuid)


# 从重置分区提取种子和服务端选项。
def _parse_reset(raw: Any) -> ResetConfig:
    """解析 ``[reset]`` 分区：可选 seed 与开放透传的 options。"""
    data = _toml.table_or_empty(raw, "reset")
    _toml.reject_unknown(data, {"seed", "options"}, "reset")
    return ResetConfig(
        seed=_toml.optional_integer(data, "seed", "reset"),
        options=_parse_reset_options(data.get("options")),
    )


# 保留任务自定义选项并检查组件参数的嵌套结构。
def _parse_reset_options(raw: Any) -> dict[str, Any]:
    """解析 ``[reset.options]``：开放透传，但要求值可序列化为 protobuf Struct。

    ``components`` 额外做「组件 ID → 参数表」的形状校验，组件 ID 与参数键
    仍由服务端权威校验；未知顶层键保留，供任务环境读取自身选项。
    """
    if raw is None:
        return {}
    data = _toml.table(raw, "reset.options")
    components = data.get("components")
    if components is not None:
        raw_components = _toml.table(components, "reset.options.components")
        component_table: dict[str, Any] = {}
        for component_id, params in raw_components.items():
            component_path = f"reset.options.components.{component_id}"
            param_table = _toml.table(params, component_path)
            for key, value in param_table.items():
                _toml.require_json_compatible(value, f"{component_path}.{key}")
            component_table[component_id] = param_table
        data["components"] = component_table
    for key, value in data.items():
        if key != "components":
            _toml.require_json_compatible(value, f"reset.options.{key}")
    return data
