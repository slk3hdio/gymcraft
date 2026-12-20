"""LLM 任务、观测渲染与 Chat Completions 的配置和 TOML 加载。"""

from __future__ import annotations

from dataclasses import dataclass, field
from pathlib import Path
from typing import Any

from gymcraft import _toml
from gymcraft.llm.types import LAST_ACTIONS_FIELD
from gymcraft.types import OBS_CHAT, OBS_HEALTH_LOG

DEFAULT_LLM_CONFIG_PATH = _toml.DEFAULT_CONFIG_DIR / "llm.toml"
# LLM 配置不含环境字段；API key 等敏感值优先通过环境变量提供。
LLM_CONFIG_TEMPLATE = """\
# GymCraft LLM 配置。
# task = \"Describe the task for the LLM here.\"
history_turns = 500
default_timeout_seconds = 10.0
max_timeout_seconds = 60.0
max_invalid_retries = 2

[render]
float_precision = 2
feedback_fields = [\"last_actions\", \"gymcraft:chat\", \"gymcraft:health_log\"]

[completions]
# base_url = \"https://api.openai.com/v1\"
# api_key = \"sk-...\"
# model = \"your-model-id\"
max_retries = 3
retry_delay = 1.0

[completions.params]

[completions.extra_body]
"""
_LLM_ROOT_KEYS = frozenset(
    {
        "task",
        "history_turns",
        "default_timeout_seconds",
        "max_timeout_seconds",
        "max_invalid_retries",
        "render",
        "completions",
    }
)


# LLM 文本观测的显示参数与字段展示位置配置。
@dataclass(frozen=True)
class RenderConfig:
    """控制观测文本精度，以及各观测字段进入反馈位还是状态位。

    渲染不做任何条数裁剪（后端返回多少就渲染多少）；条目数量由环境侧
    reset options 的 ``components`` 键控制。
    """

    float_precision: int = 2
    # 渲染进每步动作反馈（位置 1）的字段；其余字段只在最新状态（位置 2）显示。
    feedback_fields: tuple[str, ...] = (LAST_ACTIONS_FIELD, OBS_CHAT, OBS_HEALTH_LOG)

    # 对照观测组件注册表校验反馈字段。
    def __post_init__(self) -> None:
        """拒绝负精度与未知字段名（对照观测注册表校验）。"""
        if self.float_precision < 0:
            raise ValueError("float_precision must not be negative")
        # 延迟导入观测注册表：config 被 llm 包导入时避免 import 期循环依赖。
        from gymcraft.llm.components.observations import OBSERVATION_REGISTRY

        known = set(OBSERVATION_REGISTRY.field_ids())
        unknown = [field for field in self.feedback_fields if field not in known]
        if unknown:
            raise ValueError(f"unknown feedback_fields: {unknown}")


# Chat Completions 客户端与请求参数配置。
@dataclass(frozen=True)
class CompletionsConfig:
    """OpenAI 兼容客户端、模型名与 ``chat.completions.create`` 的额外参数。

    ``params`` 直接透传给 ``create``（如 ``temperature``/``max_tokens``）；
    ``extra_body`` 用于供应商私有字段（如 ``reasoning_effort``）。
    ``max_retries`` 是总尝试次数（含首次），``retry_delay`` 是退避基准秒数。
    """

    base_url: str | None = None
    api_key: str | None = None
    model: str | None = None
    params: dict[str, Any] = field(default_factory=dict)
    extra_body: dict[str, Any] = field(default_factory=dict)
    max_retries: int = 3
    retry_delay: float = 1.0

    # 校验模型连接参数和请求选项，避免覆盖调用方管理的键。
    def __post_init__(self) -> None:
        """校验可选字符串、重试参数与保留键冲突。"""
        for name, value in (
            ("base_url", self.base_url),
            ("api_key", self.api_key),
            ("model", self.model),
        ):
            if value is None:
                continue
            if not isinstance(value, str):
                raise ValueError(f"{name} must be a string")
            if not value.strip():
                raise ValueError(f"{name} must not be empty")
        if isinstance(self.max_retries, bool) or not isinstance(self.max_retries, int):
            raise ValueError("max_retries must be an integer")
        if self.max_retries < 1:
            raise ValueError("max_retries must be at least 1")
        if isinstance(self.retry_delay, bool) or not isinstance(self.retry_delay, (int, float)):
            raise ValueError("retry_delay must be a number")
        if self.retry_delay < 0:
            raise ValueError("retry_delay must not be negative")
        if not isinstance(self.params, dict):
            raise ValueError("completions.params must be a table")
        if not isinstance(self.extra_body, dict):
            raise ValueError("completions.extra_body must be a table")
        # model/messages/stream/extra_body 由 chat_completion_text 统一管理，
        # 若允许出现在 params 中会与显式参数冲突或破坏非流式约定。
        reserved = {"model", "messages", "stream", "extra_body"}
        overlap = sorted(reserved & set(self.params))
        if overlap:
            raise ValueError(f"completions.params must not contain reserved keys: {overlap}")
        if any(not isinstance(key, str) for key in self.params):
            raise ValueError("completions.params keys must be strings")
        if any(not isinstance(key, str) for key in self.extra_body):
            raise ValueError("completions.extra_body keys must be strings")


# LLM wrapper 的回合、超时、历史和观测渲染默认配置。
@dataclass(frozen=True)
class LLMEnvConfig:
    """集中配置薄 wrapper 使用的可复用工具组件与 Chat Completions 参数。"""

    history_turns: int = 500
    default_timeout_seconds: float = 10.0
    max_timeout_seconds: float = 60.0
    max_invalid_retries: int = 2
    render: RenderConfig = field(default_factory=RenderConfig)
    completions: CompletionsConfig = field(default_factory=CompletionsConfig)
    task: str | None = None

    # 检查历史容量和允许的纠错次数。
    def __post_init__(self) -> None:
        """校验历史容量和非法输出重试次数。"""
        if self.history_turns < 0:
            raise ValueError("history_turns must not be negative")
        if self.max_invalid_retries < 0:
            raise ValueError("max_invalid_retries must not be negative")

    # 从给定路径解析独立的模型配置并报告错误位置。
    @classmethod
    def load(cls, path: str | Path) -> LLMEnvConfig:
        """从 LLM 专用 TOML 文件加载配置并做严格校验。

        参数:
            path: 以 task/history_turns/render/completions 为顶层键的 TOML 文件。
        返回:
            解析并校验后的 LLM 配置对象；空文件等价于全默认配置。
        """
        data = _toml.read_toml(path)
        try:
            _toml.reject_unknown(data, _LLM_ROOT_KEYS, "<root>")
            return _parse_llm(data)
        except ValueError as exc:
            raise ValueError(f"配置文件 {Path(path)} 校验失败: {exc}") from exc


# 按需创建模型配置模板并返回校验后的配置。
def load_llm_config(path: str | Path | None = None) -> LLMEnvConfig:
    """加载 LLM 配置；目标文件不存在时先写入默认模板。

    参数:
        path: 可选 LLM 配置路径，缺省为运行目录下的 ``.gymcraft/llm.toml``。
    返回:
        LLM wrapper 与 Chat Completions 配置对象。
    """
    config_path = _toml.ensure_config_file(
        DEFAULT_LLM_CONFIG_PATH if path is None else Path(path),
        LLM_CONFIG_TEMPLATE,
    )
    return LLMEnvConfig.load(config_path)


# 读取可省略的任务描述，拒绝空白文本。
def _parse_task(raw: Any) -> str | None:
    """解析顶层 task：缺省返回 None，存在时必须是非空字符串。"""
    if raw is None:
        return None
    if not isinstance(raw, str):
        raise ValueError(f"配置项 task 必须是字符串，实际为 {type(raw).__name__}")
    if not raw.strip():
        raise ValueError("配置项 task 必须是非空字符串")
    return raw


# 将顶层字段和子表转换为完整的 LLM 配置。
def _parse_llm(data: dict[str, Any]) -> LLMEnvConfig:
    """解析 LLM 专用文件的根表并构造 ``LLMEnvConfig``。"""
    default = LLMEnvConfig()
    return LLMEnvConfig(
        task=_parse_task(data.get("task")),
        history_turns=_toml.integer(data, "history_turns", "<root>", default.history_turns),
        default_timeout_seconds=_toml.number(
            data, "default_timeout_seconds", "<root>", default.default_timeout_seconds
        ),
        max_timeout_seconds=_toml.number(data, "max_timeout_seconds", "<root>", default.max_timeout_seconds),
        max_invalid_retries=_toml.integer(data, "max_invalid_retries", "<root>", default.max_invalid_retries),
        render=_parse_render(data.get("render")),
        completions=_parse_completions(data.get("completions")),
    )


# 将渲染分区解析为精度和反馈字段设置。
def _parse_render(raw: Any) -> RenderConfig:
    """解析 ``[render]`` 分区并构造 ``RenderConfig``（字段名由其校验）。"""
    data = _toml.table_or_empty(raw, "render")
    _toml.reject_unknown(data, {"float_precision", "feedback_fields"}, "render")
    default = RenderConfig()
    return RenderConfig(
        float_precision=_toml.integer(data, "float_precision", "render", default.float_precision),
        feedback_fields=_toml.string_tuple(data, "feedback_fields", "render", default.feedback_fields),
    )


# 将补全分区解析为客户端和模型请求参数。
def _parse_completions(raw: Any) -> CompletionsConfig:
    """解析 ``[completions]``：客户端连接、模型、请求参数与重试策略。"""
    data = _toml.table_or_empty(raw, "completions")
    _toml.reject_unknown(
        data,
        {"base_url", "api_key", "model", "params", "extra_body", "max_retries", "retry_delay"},
        "completions",
    )
    default = CompletionsConfig()
    return CompletionsConfig(
        base_url=_toml.optional_string(data, "base_url", "completions"),
        api_key=_toml.optional_string(data, "api_key", "completions"),
        model=_toml.optional_string(data, "model", "completions"),
        params=_toml.json_table(data.get("params"), "completions.params"),
        extra_body=_toml.json_table(data.get("extra_body"), "completions.extra_body"),
        max_retries=_toml.integer(data, "max_retries", "completions", default.max_retries),
        retry_delay=_toml.number(data, "retry_delay", "completions", default.retry_delay),
    )
