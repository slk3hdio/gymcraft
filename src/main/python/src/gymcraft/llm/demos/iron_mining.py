"""使用通用 Chat Completions LLM 完成从空手到获取粗铁的完整任务。"""

from __future__ import annotations

import argparse
import json
from pathlib import Path
from typing import Any, TextIO

from dotenv import load_dotenv
from openai import OpenAI

from gymcraft import GymCraftEnv
from gymcraft.llm import LLMGymCraftEnv, chat_completion_text
from gymcraft.llm.demos._common import add_common_arguments, resolve_configs


EXPECTED_ENV_TYPE = "gymcraft:iron_mining"
DEFAULT_TASK = """You control a Minecraft Mob starting with an empty inventory. The objective is to get at least one `minecraft:raw_iron` into your inventory.
The training area provides oak logs, stone, and a piece of iron ore, but no tools or crafting tables. You must: gather logs by hand; craft planks and a crafting table using the 2x2 crafting grid via `/open_menu self`; move the crafting table to your main hand and place it using `/set_block`; open the crafting table's 3x3 menu to craft a wooden pickaxe; mine cobblestone and craft a stone pickaxe; and finally, use the stone pickaxe to mine the iron ore and collect the raw iron. Do not guess GUI indices. The task will fail if the iron ore is broken with the wrong tool and does not drop raw iron."""


def write_trace(handle: TextIO | None, record: dict[str, Any]) -> None:
    """把单轮轨迹写为一行 JSON。

    参数:
        handle: 可选轨迹文件句柄。
        record: 当前轮的可序列化记录。
    """
    if handle is None:
        return
    handle.write(json.dumps(record, ensure_ascii=False) + "\n")
    handle.flush()


# 使用 args 中的环境配置建立连接，用独立的模型配置驱动回合。
def run(args: argparse.Namespace) -> None:
    """连接铁矿任务环境并驱动一个由服务端决定长度的 LLM 回合。

    参数:
        args: 命令行解析后的连接、模型和回合配置。
    """
    config = args.config
    completions = args.llm_config.completions
    client = OpenAI(api_key=completions.api_key, base_url=completions.base_url)
    base_env = GymCraftEnv(config)
    env_type = str(base_env.remote_metadata.get("env_type_id", ""))
    if env_type != EXPECTED_ENV_TYPE:
        base_env.close()
        raise RuntimeError(f"需要连接 {EXPECTED_ENV_TYPE}，当前环境为 {env_type or 'unknown'}")

    env = LLMGymCraftEnv(base_env, args.llm_config)
    trace_handle: TextIO | None = None
    try:
        if args.trace is not None:
            trace_path = Path(args.trace)
            trace_path.parent.mkdir(parents=True, exist_ok=True)
            trace_handle = trace_path.open("w", encoding="utf-8")
        context, reset_info = env.reset(
            seed=config.reset.seed,
            options=config.reset_options(),
        )
        write_trace(trace_handle, {"event": "reset", "context": context, "info": reset_info})
        # 不在客户端计步：循环只在环境返回 terminated/truncated 时结束。
        turn = 0
        while True:
            turn += 1
            model_text = chat_completion_text(
                client,
                completions.model or "",
                context["messages"],
                extra_body=completions.extra_body or {"thinking": {"type": "disabled"}},
                params=completions.params,
                max_retries=completions.max_retries,
                retry_delay=completions.retry_delay,
            )
            print(f"\n===== LLM turn {turn} =====\n{json.dumps(context['messages'], indent=2)}\n{model_text}")
            context, reward, terminated, truncated, info = env.step(model_text)
            action_state = info.get("action_state", {})
            print(
                f"reward={reward:+.3f} stage={info.get('stage', 'unknown')} "
                f"terminated={terminated} truncated={truncated} advanced={info.get('advanced')}\n"
                f"action={action_state.get('status', 'not-advanced')} "
                f"{action_state.get('description', info.get('action_error', ''))}"
            )
            write_trace(
                trace_handle,
                {
                    "event": "step",
                    "turn": turn,
                    "model_text": model_text,
                    "reward": reward,
                    "terminated": terminated,
                    "truncated": truncated,
                    "info": info,
                    "next_context": context,
                },
            )
            if terminated or truncated:
                break
    finally:
        if trace_handle is not None:
            trace_handle.close()
        env.close()


# 按命令行参数分别解析环境与 LLM 配置，补齐本演示的重置选项。
def main() -> None:
    """解析命令行参数并启动铁矿 LLM demo。"""
    load_dotenv()
    parser = argparse.ArgumentParser(description="Run an LLM in the GymCraft iron-mining task")
    add_common_arguments(parser)
    parser.add_argument("--trace", help="可选 JSONL 轨迹输出路径")
    args = parser.parse_args()
    args.config, args.llm_config = resolve_configs(parser, args, DEFAULT_TASK)

    # 仅补齐演示专属的默认值，修改的是本轮独立的选项副本。
    reset_options = args.config.reset.options
    reset_options.setdefault("disable_vanilla_ai", True)
    # 服务端步数上限由 reset.options.max_steps 控制；demo 不注入客户端默认值。
    components = reset_options.setdefault("components", {})
    components.setdefault("nearby_blocks", {}).setdefault("max_blocks", 20)
    components.setdefault("interesting_blocks", {}).setdefault("max_blocks", 20)

    run(args)


if __name__ == "__main__":
    main()
