"""验证内置 demo 的双配置读取、自动创建与「CLI > 配置 > 默认」优先级。"""

from __future__ import annotations

import os
import sys
import tempfile
import unittest
from pathlib import Path
from typing import Any
from unittest.mock import Mock, patch

from gymcraft.demos import parkour_q_learning
from gymcraft.llm.demos import iron_golem_warden, iron_mining, llm_chat

# 环境文件只覆盖连接与 reset（含 components）。
ENVIRONMENT_CONFIG_TEXT = """\
[environment]
address = "config:1234"
[reset]
seed = 3
[reset.options]
max_steps = 512
[reset.options.components.interesting_blocks]
max_blocks = 8
"""
# LLM 文件以 wrapper 标量、render 与 completions 为顶层配置。
LLM_CONFIG_TEXT = """\
task = "config task"
history_turns = 7
[completions]
base_url = "https://config.example/v1"
model = "config-model"
[completions.params]
temperature = 0.3
"""


def write_config(content: str) -> str:
    """把 TOML 文本写入临时文件并返回路径（调用方负责清理）。"""
    handle = tempfile.NamedTemporaryFile("w", suffix=".toml", delete=False, encoding="utf-8")
    with handle:
        handle.write(content)
    return handle.name


# demo 入口测试：只校验参数解析与配置合并，不真正连接 gRPC。
class DemoConfigTests(unittest.TestCase):
    """覆盖各 demo 的双配置读取、缺省补全和 CLI 覆盖。"""

    def setUp(self) -> None:
        """隔离 API 环境变量、.env 与开发者运行目录中的本地配置。"""
        env = patch.dict(os.environ, {"LLM_API_KEY": "test-key", "LLM_MODEL": "test-model"}, clear=False)
        env.start()
        self.addCleanup(env.stop)
        for module in (iron_golem_warden, iron_mining, llm_chat):
            loader = patch.object(module, "load_dotenv", lambda: None)
            loader.start()
            self.addCleanup(loader.stop)
        # 默认路径指向不存在的临时文件，以覆盖 demo 启动时的自动创建行为。
        temporary_directory = tempfile.TemporaryDirectory()
        self.addCleanup(temporary_directory.cleanup)
        root = Path(temporary_directory.name) / ".gymcraft"
        self.default_environment_path = root / "environment.toml"
        self.default_llm_path = root / "llm.toml"
        environment_patch = patch(
            "gymcraft.config.DEFAULT_ENVIRONMENT_CONFIG_PATH", self.default_environment_path
        )
        llm_patch = patch("gymcraft.llm.config.DEFAULT_LLM_CONFIG_PATH", self.default_llm_path)
        environment_patch.start()
        llm_patch.start()
        self.addCleanup(environment_patch.stop)
        self.addCleanup(llm_patch.stop)

    def _run_main(
        self,
        module: Any,
        entry_name: str,
        argv: list[str],
        environment_config: str | None,
        llm_config: str | None = None,
    ) -> Any:
        """调用 demo 的 main()，写入指定配置并返回入口函数收到的 args。"""
        entry: Any = Mock()
        command = ["gymcraft-demo demo", *argv]
        if environment_config is not None:
            path = write_config(environment_config)
            self.addCleanup(Path(path).unlink, missing_ok=True)
            command.extend(["--environment-config", path])
        if llm_config is not None:
            path = write_config(llm_config)
            self.addCleanup(Path(path).unlink, missing_ok=True)
            command.extend(["--llm-config", path])
        with patch.object(module, entry_name, entry), patch.object(sys, "argv", command):
            module.main()
        entry.assert_called_once()
        return entry.call_args.args[0]

    def test_default_config_files_are_loaded_without_flags(self) -> None:
        """未传配置参数时读取运行目录下 .gymcraft 中的环境与 LLM 配置。"""
        environment_path = Path(
            write_config('[environment]\naddress = "default:1"\n')
        )
        llm_path = Path(write_config('task = "default file task"\n[completions]\nmodel = "default-file-model"\n'))
        self.addCleanup(environment_path.unlink, missing_ok=True)
        self.addCleanup(llm_path.unlink, missing_ok=True)

        with (
            patch("gymcraft.config.DEFAULT_ENVIRONMENT_CONFIG_PATH", environment_path),
            patch("gymcraft.llm.config.DEFAULT_LLM_CONFIG_PATH", llm_path),
        ):
            args = self._run_main(iron_mining, "run", ["entity-uuid"], None)

        self.assertEqual("default file task", args.llm_config.task)
        self.assertEqual("default:1", args.config.environment.address)
        self.assertEqual("default-file-model", args.llm_config.completions.model)

    def test_explicit_configs_override_default_files(self) -> None:
        """显式环境及 LLM 配置路径优先于默认文件。"""
        default_environment = Path(write_config('[environment]\naddress = "default:1"\n'))
        default_llm = Path(write_config('task = "default file task"\n[completions]\nmodel = "default-model"\n'))
        self.addCleanup(default_environment.unlink, missing_ok=True)
        self.addCleanup(default_llm.unlink, missing_ok=True)

        with (
            patch("gymcraft.config.DEFAULT_ENVIRONMENT_CONFIG_PATH", default_environment),
            patch("gymcraft.llm.config.DEFAULT_LLM_CONFIG_PATH", default_llm),
        ):
            args = self._run_main(
                iron_mining,
                "run",
                ["entity-uuid"],
                ENVIRONMENT_CONFIG_TEXT,
                LLM_CONFIG_TEXT,
            )

        self.assertEqual("config task", args.llm_config.task)
        self.assertEqual("config-model", args.llm_config.completions.model)

    def test_llm_demo_creates_missing_default_configs(self) -> None:
        """LLM demo 启动时自动创建两份默认配置。"""
        self._run_main(iron_mining, "run", ["entity-uuid"], None)

        self.assertTrue(self.default_environment_path.is_file())
        self.assertTrue(self.default_llm_path.is_file())

    def test_iron_mining_reads_configs_and_fills_demo_defaults(self) -> None:
        """两类配置提供的值生效，demo 必需的组件默认值只在缺省时补齐。"""
        args = self._run_main(
            iron_mining, "run", ["entity-uuid"], ENVIRONMENT_CONFIG_TEXT, LLM_CONFIG_TEXT
        )
        config = args.config

        self.assertEqual("entity-uuid", config.environment.entity_uuid)
        self.assertEqual("config:1234", config.environment.address)
        self.assertEqual("config task", args.llm_config.task)
        self.assertEqual(3, config.reset.seed)
        options = config.reset_options()
        self.assertEqual(512, options["max_steps"])
        self.assertEqual(8, options["components"]["interesting_blocks"]["max_blocks"])
        self.assertEqual(20, options["components"]["nearby_blocks"]["max_blocks"])
        self.assertEqual(7, args.llm_config.history_turns)
        self.assertEqual("config-model", args.llm_config.completions.model)
        self.assertEqual({"temperature": 0.3}, args.llm_config.completions.params)

    def test_iron_mining_cli_overrides_configs(self) -> None:
        """命令行显式值优先于两类配置文件。"""
        args = self._run_main(
            iron_mining,
            "run",
            ["entity-uuid", "--task", "cli task", "--address", "cli:1", "--seed", "9", "--model", "cli-model"],
            ENVIRONMENT_CONFIG_TEXT,
            LLM_CONFIG_TEXT,
        )
        config = args.config

        self.assertEqual("cli task", args.llm_config.task)
        self.assertEqual("cli:1", config.environment.address)
        self.assertEqual(9, config.reset.seed)
        self.assertEqual("cli-model", args.llm_config.completions.model)

    def test_iron_mining_without_configs_keeps_previous_defaults(self) -> None:
        """不传配置参数时保持原有默认值。"""
        args = self._run_main(iron_mining, "run", ["entity-uuid"], None)
        config = args.config

        self.assertEqual(iron_mining.DEFAULT_TASK, args.llm_config.task)
        self.assertEqual("localhost:50051", config.environment.address)
        self.assertIsNone(config.reset.seed)
        options = config.reset_options()
        self.assertNotIn("max_steps", options)
        self.assertEqual(20, options["components"]["nearby_blocks"]["max_blocks"])
        self.assertEqual(20, options["components"]["interesting_blocks"]["max_blocks"])
        self.assertEqual("test-key", args.llm_config.completions.api_key)
        self.assertEqual("test-model", args.llm_config.completions.model)

    def test_iron_golem_warden_reads_configs(self) -> None:
        """铁傀儡 demo 同样合并连接、reset 与 completions。"""
        args = self._run_main(
            iron_golem_warden,
            "run",
            ["entity-uuid"],
            ENVIRONMENT_CONFIG_TEXT,
            LLM_CONFIG_TEXT,
        )
        config = args.config

        self.assertEqual("config task", args.llm_config.task)
        self.assertEqual("config:1234", config.environment.address)
        self.assertEqual(3, config.reset.seed)
        options = config.reset_options()
        self.assertEqual(512, options["max_steps"])
        self.assertEqual(20, options["components"]["nearby_blocks"]["max_blocks"])
        self.assertEqual(7, args.llm_config.history_turns)
        self.assertEqual("config-model", args.llm_config.completions.model)

    def test_parkour_reads_seed_and_reset_options(self) -> None:
        """跑酷 demo 的 seed 同时用于环境 reset 与 Q-learning RNG。"""
        args = self._run_main(
            parkour_q_learning,
            "train",
            ["entity-uuid"],
            '[environment]\naddress = "config:1234"\n[reset]\nseed = 4\n[reset.options]\nmax_steps = 99\n',
        )
        config = args.config

        self.assertEqual("config:1234", config.environment.address)
        self.assertEqual(4, config.reset.seed)
        self.assertEqual(4, args.rng_seed)
        self.assertEqual(99, config.reset_options()["max_steps"])
        self.assertTrue(config.reset_options()["disable_vanilla_ai"])

    def test_parkour_without_config_keeps_zero_rng_seed(self) -> None:
        """纯环境 demo 只创建环境配置，且缺省 RNG 种子为 0。"""
        args = self._run_main(parkour_q_learning, "train", ["entity-uuid"], None)
        config = args.config

        self.assertIsNone(config.reset.seed)
        self.assertEqual(0, args.rng_seed)
        self.assertNotIn("max_steps", config.reset_options())
        self.assertEqual("minecraft:stone", config.reset_options()["block"])
        self.assertTrue(self.default_environment_path.is_file())
        self.assertFalse(self.default_llm_path.exists())

    def test_llm_chat_reads_task_and_llm_config(self) -> None:
        """llm-chat 从两份配置读取任务、地址与 LLM wrapper 参数。"""
        args = self._run_main(
            llm_chat, "run", ["entity-uuid"], ENVIRONMENT_CONFIG_TEXT, LLM_CONFIG_TEXT
        )
        config = args.config

        self.assertEqual("config task", args.llm_config.task)
        self.assertEqual("config:1234", config.environment.address)
        self.assertEqual(7, args.llm_config.history_turns)
        self.assertEqual("config-model", args.llm_config.completions.model)
        self.assertTrue(config.reset_options()["disable_vanilla_ai"])

    def test_llm_chat_config_can_disable_vanilla_ai(self) -> None:
        """未显式传 --disable-vanilla-ai 时尊重环境配置值。"""
        args = self._run_main(
            llm_chat,
            "run",
            ["entity-uuid"],
            '[reset.options]\ndisable_vanilla_ai = false\n',
            LLM_CONFIG_TEXT,
        )

        self.assertFalse(args.config.reset_options()["disable_vanilla_ai"])

    def test_llm_chat_cli_flag_overrides_config(self) -> None:
        """显式 --no-disable-vanilla-ai 覆盖环境配置文件。"""
        args = self._run_main(
            llm_chat,
            "run",
            ["entity-uuid", "--no-disable-vanilla-ai"],
            '[reset.options]\ndisable_vanilla_ai = true\n',
            LLM_CONFIG_TEXT,
        )

        self.assertFalse(args.config.reset_options()["disable_vanilla_ai"])

    def test_demos_do_not_parse_client_side_max_steps(self) -> None:
        """demo 不暴露 --max-steps；步数上限只由 reset.options.max_steps 控制。"""
        cases = (
            (llm_chat, "run"),
            (iron_mining, "run"),
            (iron_golem_warden, "run"),
            (parkour_q_learning, "train"),
        )
        for module, entry in cases:
            with self.subTest(module=module.__name__):
                llm_config = None if module is parkour_q_learning else LLM_CONFIG_TEXT
                args = self._run_main(
                    module, entry, ["entity-uuid"], ENVIRONMENT_CONFIG_TEXT, llm_config
                )

                self.assertFalse(hasattr(args, "max_steps"))
                self.assertEqual(512, args.config.reset_options()["max_steps"])


if __name__ == "__main__":
    unittest.main()
