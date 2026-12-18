"""统一分发 GymCraft 安装包内置的命令行演示。"""

from __future__ import annotations

import argparse
import importlib
import sys
from types import ModuleType


DEMO_MODULES = {
    "parkour": "gymcraft.demos.parkour_q_learning",
    "llm-chat": "gymcraft.llm.demos.llm_chat",
    "iron-mining": "gymcraft.llm.demos.iron_mining",
    "iron-golem-warden": "gymcraft.llm.demos.iron_golem_warden",
}


# 延迟加载命令模块，让基础安装也能使用独立的跑酷演示。
def _load_module(name: str, extra: str) -> ModuleType:
    """加载名称为 name 的入口，缺少已知可选依赖时提示安装对应 extra。"""
    try:
        return importlib.import_module(name)
    except ModuleNotFoundError as exc:
        if exc.name not in {"jinja2", "openai", "dotenv", "mcp"}:
            raise
        raise SystemExit(f'缺少依赖 {exc.name}，请执行 pip install "gymcraft[{extra}]"') from exc


# MCP 命令也需要在导入 LLM 子包之前提供安装提示。
def mcp_main() -> None:
    """按需加载并运行环境交互 MCP 服务器。"""
    _load_module("gymcraft.llm.mcp_server", "mcp").main()


# 统一分发演示命令，保留剩余命令行参数。
def main() -> None:
    """解析演示名称，并将剩余参数转交给对应演示入口。"""
    parser = argparse.ArgumentParser(
        prog="gymcraft-demo",
        description="运行 GymCraft 内置演示",
    )
    parser.add_argument(
        "demo",
        choices=DEMO_MODULES,
        help="演示名称；使用 'gymcraft-demo <名称> --help' 查看具体参数",
    )
    # 仅解析首个位置参数，后续参数由各演示自己的解析器处理。
    args = parser.parse_args(sys.argv[1:2])
    module = _load_module(DEMO_MODULES[args.demo], "llm")
    sys.argv = [f"gymcraft-demo {args.demo}", *sys.argv[2:]]
    module.main()


if __name__ == "__main__":
    main()
