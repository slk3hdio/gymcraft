"""调用通用 Chat Completions API 驱动 GymCraft LLM 环境形成闭环。"""

from __future__ import annotations

import argparse

from dotenv import load_dotenv
from openai import OpenAI

from gymcraft import GymCraftEnv
from gymcraft.llm import LLMGymCraftEnv, chat_completion_text
from gymcraft.llm.demos._common import add_common_arguments, resolve_configs


# 使用 args 中的环境配置建立连接，用独立的模型配置驱动回合。
def run(args: argparse.Namespace) -> None:
    """连接 Minecraft 与 Chat Completions 服务，并运行一个由服务端决定长度的 episode。"""
    config = args.config
    completions = args.llm_config.completions
    client = OpenAI(api_key=completions.api_key, base_url=completions.base_url)
    base_env = GymCraftEnv(config)
    env = LLMGymCraftEnv(base_env, args.llm_config)
    try:
        context, _ = env.reset(
            seed=config.reset.seed,
            options=config.reset_options(),
        )
        # 不在客户端计步：循环只在环境返回 terminated/truncated 时结束。
        turn = 0
        while True:
            turn += 1
            model_text = chat_completion_text(
                client,
                completions.model or "",
                context["messages"],
                extra_body=completions.extra_body or {"reasoning_effort": "none"},
                params=completions.params,
                max_retries=completions.max_retries,
                retry_delay=completions.retry_delay,
            )
            print(f"\n===== LLM turn {turn} =====\n{model_text}")
            context, reward, terminated, truncated, info = env.step(model_text)
            print(
                f"{info.get('action_state', {}).get('description', info.get('action_error', ''))}\n"
                f"reward={reward:+.3f} terminated={terminated} truncated={truncated} "
                f"advanced={info.get('advanced')}"
            )
            if terminated or truncated:
                break
    finally:
        env.close()


# 按命令行参数分别解析环境与 LLM 配置，补齐本演示的重置选项。
def main() -> None:
    """解析环境、任务和通用 Chat Completions 连接参数。"""
    load_dotenv()
    parser = argparse.ArgumentParser(description="Run a real Chat Completions LLM against GymCraft")
    add_common_arguments(parser)
    parser.add_argument("--disable-vanilla-ai", action=argparse.BooleanOptionalAction)
    args = parser.parse_args()
    args.config, args.llm_config = resolve_configs(parser, args)

    # 仅补齐演示专属的默认值，修改的是本轮独立的选项副本。
    reset_options = args.config.reset.options
    if args.disable_vanilla_ai is not None:
        reset_options["disable_vanilla_ai"] = args.disable_vanilla_ai
    else:
        reset_options.setdefault("disable_vanilla_ai", True)

    run(args)


if __name__ == "__main__":
    main()
