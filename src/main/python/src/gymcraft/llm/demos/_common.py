"""三个 LLM 演示共用的配置文件、命令行和环境变量处理。"""

from __future__ import annotations

import argparse
import os
from dataclasses import replace

from gymcraft import EnvironmentConfig, GymCraftConfig, ResetConfig, load_environment_config
from gymcraft.llm import CompletionsConfig, LLMEnvConfig, load_llm_config


# 为演示的参数解析器添加通用选项，具体任务自行注册额外参数。
def add_common_arguments(parser: argparse.ArgumentParser) -> None:
    """向 parser 注册连接、重置、任务和模型参数。"""
    parser.add_argument("entity_uuid", nargs="?", help="受控实体 UUID（省略时取配置文件 environment.entity_uuid）")
    parser.add_argument(
        "--environment-config",
        help="环境 TOML 路径（默认当前运行目录下的 .gymcraft/environment.toml，不存在时自动创建）",
    )
    parser.add_argument(
        "--llm-config", dest="llm_path",
        help="LLM TOML 路径（默认当前运行目录下的 .gymcraft/llm.toml，不存在时自动创建）",
    )
    parser.add_argument("--task", help="指定任务提示（省略时取 llm.toml 中的 task）")
    parser.add_argument("--address", help="GymCraft gRPC 地址（省略时取配置文件 environment.address）")
    parser.add_argument("--base-url", help="Chat Completions base URL（省略时取配置或环境变量）")
    parser.add_argument("--api-key", help="Chat Completions API key（省略时取配置或环境变量）")
    parser.add_argument("--model", help="模型名（省略时取配置或环境变量）")
    parser.add_argument("--seed", type=int, help="reset seed（省略时取配置文件 reset.seed）")


# 模型连接参数依次采用命令行、配置文件和环境变量中的非空值。
def _resolve_completions(
    parser: argparse.ArgumentParser, args: argparse.Namespace, defaults: CompletionsConfig
) -> CompletionsConfig:
    """用 args 覆盖 defaults 并返回补全配置，缺失凭据时由 parser 报错。"""
    completions = replace(
        defaults,
        base_url=args.base_url
        or defaults.base_url
        or os.getenv("LLM_BASE_URL")
        or os.getenv("OPENAI_BASE_URL"),
        api_key=args.api_key
        or defaults.api_key
        or os.getenv("LLM_API_KEY")
        or os.getenv("OPENAI_API_KEY"),
        model=args.model
        or defaults.model
        or os.getenv("LLM_MODEL")
        or os.getenv("OPENAI_MODEL"),
    )
    if not completions.api_key:
        parser.error("请通过 --api-key、LLM 配置文件 completions.api_key、LLM_API_KEY 或 OPENAI_API_KEY 提供 API key")
    if not completions.model:
        parser.error("请通过 --model、LLM 配置文件 completions.model、LLM_MODEL 或 OPENAI_MODEL 指定模型")
    return completions


# 演示层独立读取两份配置，任务专属的 reset 选项由调用方补全。
def resolve_configs(
    parser: argparse.ArgumentParser, args: argparse.Namespace, default_task: str | None = None
) -> tuple[GymCraftConfig, LLMEnvConfig]:
    """合并命令行覆盖并返回环境与 LLM 配置，读取失败或缺少必需参数时由 parser 报错。"""
    try:
        base = load_environment_config(args.environment_config)
        llm = load_llm_config(args.llm_path)
    except (OSError, ValueError) as exc:
        parser.error(f"读取配置文件失败: {exc}")

    entity_uuid = args.entity_uuid or base.environment.entity_uuid
    if not entity_uuid:
        parser.error("请通过位置参数或配置文件 environment.entity_uuid 提供受控实体 UUID")
    task = args.task or llm.task or default_task
    if task is None or not task.strip():
        parser.error("请通过 --task 或 llm.toml 顶层 task 提供任务描述")

    config = GymCraftConfig(
        environment=EnvironmentConfig(address=args.address or base.environment.address, entity_uuid=entity_uuid),
        reset=ResetConfig(seed=args.seed if args.seed is not None else base.reset.seed, options=base.reset_options()),
    )
    completions = _resolve_completions(parser, args, llm.completions)
    return config, replace(llm, task=task, completions=completions)
