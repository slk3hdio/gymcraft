"""环境和扩展配置共用的 TOML 文件操作与字段校验。"""

from __future__ import annotations

import tomllib
from collections.abc import Collection
from pathlib import Path
from typing import Any, cast

# 保持相对路径，按加载时的工作目录查找两类配置。
DEFAULT_CONFIG_DIR = Path(".gymcraft")


# 按给定路径独占创建模板，返回实际使用的路径。
def ensure_config_file(path: Path, template: str) -> Path:
    """确保配置文件存在；以独占创建避免并发启动时覆盖其他进程写入的内容。"""
    if not path.exists():
        path.parent.mkdir(parents=True, exist_ok=True)
        try:
            with path.open("x", encoding="utf-8") as handle:
                handle.write(template)
        except FileExistsError:
            pass
    return path


# 从指定文件读取根表，保留文件路径以便定位语法错误。
def read_toml(path: str | Path) -> dict[str, Any]:
    """读取 TOML 根表，并把语法或编码错误转换为带路径的 ValueError。"""
    config_path = Path(path)
    with config_path.open("rb") as handle:
        try:
            return tomllib.load(handle)
        except (tomllib.TOMLDecodeError, UnicodeDecodeError) as exc:
            raise ValueError(f"配置文件 {config_path} 不是合法 TOML: {exc}") from exc


# 可选分区缺失时返回新的空表。
def table_or_empty(raw: Any, path: str) -> dict[str, Any]:
    """解析可省略的分区：None 视为空表，否则必须是表。"""
    if raw is None:
        return {}
    return table(raw, path)


# 对开放分区逐项校验，返回可序列化的键值表。
def json_table(raw: Any, path: str) -> dict[str, Any]:
    """解析可省略的开放表，并要求所有值可被 protobuf Struct 表示。"""
    if raw is None:
        return {}
    data = table(raw, path)
    for key, value in data.items():
        require_json_compatible(value, f"{path}.{key}")
    return data


# 检查分区结构并复制顶层字典，避免修改输入。
def table(raw: Any, path: str) -> dict[str, Any]:
    """要求值为表，并校验键均为字符串（tomllib 的键本应总是字符串）。"""
    if not isinstance(raw, dict):
        raise ValueError(f"配置项 {path} 必须是表，实际为 {type(raw).__name__}")
    data = cast(dict[str, Any], dict(raw))
    non_string = [key for key in data if not isinstance(key, str)]
    if non_string:
        raise ValueError(f"配置项 {path} 的键必须是字符串，存在非字符串键: {non_string}")
    return data


# 根据当前分区路径和允许的键检查未知字段。
def reject_unknown(data: dict[str, Any], allowed: Collection[str], path: str) -> None:
    """拒绝分区中的未知键，并在错误消息中列出允许的键集合。"""
    unknown = sorted(set(data) - set(allowed))
    if unknown:
        raise ValueError(f"配置项 {path} 存在未知键: {unknown}（允许: {sorted(allowed)}）")


# 读取字符串，未指定时采用调用方的默认值。
def string(data: dict[str, Any], key: str, path: str, default: str) -> str:
    """读取字符串字段；缺省时返回默认，类型不符抛 ValueError。"""
    value = data.get(key, default)
    if not isinstance(value, str):
        raise ValueError(f"配置项 {path}.{key} 必须是字符串，实际为 {type(value).__name__}")
    return value


# 读取可选字符串，允许省略但不做类型转换。
def optional_string(data: dict[str, Any], key: str, path: str) -> str | None:
    """读取可空字符串字段；缺省时返回 None，类型不符抛 ValueError。"""
    value = data.get(key)
    if value is None:
        return None
    if not isinstance(value, str):
        raise ValueError(f"配置项 {path}.{key} 必须是字符串，实际为 {type(value).__name__}")
    return value


# 读取整数并拒绝布尔值，缺省时返回默认值。
def integer(data: dict[str, Any], key: str, path: str, default: int) -> int:
    """读取整数字段；布尔值按类型不符拒绝（bool 是 int 的子类）。"""
    value = data.get(key, default)
    if isinstance(value, bool) or not isinstance(value, int):
        raise ValueError(f"配置项 {path}.{key} 必须是整数，实际为 {type(value).__name__}")
    return value


# 读取可选整数，保留未指定和零的区别。
def optional_integer(data: dict[str, Any], key: str, path: str) -> int | None:
    """读取可空整数字段；缺省时返回 None，布尔值按类型不符拒绝。"""
    value = data.get(key)
    if value is None:
        return None
    if isinstance(value, bool) or not isinstance(value, int):
        raise ValueError(f"配置项 {path}.{key} 必须是整数，实际为 {type(value).__name__}")
    return value


# 读取数值并统一转换为浮点数。
def number(data: dict[str, Any], key: str, path: str, default: float) -> float:
    """读取数值字段；接受整数并归一为 float，布尔值按类型不符拒绝。"""
    value = data.get(key, default)
    if isinstance(value, bool) or not isinstance(value, (int, float)):
        raise ValueError(f"配置项 {path}.{key} 必须是数值，实际为 {type(value).__name__}")
    return float(value)


# 读取字符串数组，返回不可变元组。
def string_tuple(
    data: dict[str, Any],
    key: str,
    path: str,
    default: tuple[str, ...],
) -> tuple[str, ...]:
    """读取字符串数组字段并归一为 tuple；缺省时返回默认。"""
    value = data.get(key)
    if value is None:
        return default
    if not isinstance(value, list) or not all(isinstance(item, str) for item in value):
        raise ValueError(f"配置项 {path}.{key} 必须是字符串数组")
    return tuple(value)


# 递归检查开放配置中的值，出错时报告完整字段路径。
def require_json_compatible(value: Any, path: str) -> None:
    """递归要求值可被 protobuf Struct 表示；TOML 的日期/时间类型在此拒绝。"""
    if isinstance(value, (str, bool, int, float)):
        return
    if isinstance(value, list):
        for index, item in enumerate(value):
            require_json_compatible(item, f"{path}[{index}]")
        return
    if isinstance(value, dict):
        for key, item in value.items():
            if not isinstance(key, str):
                raise ValueError(f"配置项 {path} 的键必须是字符串，存在非字符串键: {key!r}")
            require_json_compatible(item, f"{path}.{key}")
        return
    raise ValueError(
        f"配置项 {path} 必须是字符串/数值/布尔/数组/表，实际为 {type(value).__name__}"
    )
