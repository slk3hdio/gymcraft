"""验证跑酷 demo 的配置读取与参数边界。"""

from __future__ import annotations

import sys
import tempfile
import unittest
from pathlib import Path
from typing import Any
from unittest.mock import Mock, patch

from gymcraft.demos import parkour_q_learning


def write_config(content: str) -> str:
    """把 TOML 文本写入临时文件并返回路径（调用方负责清理）。"""
    handle = tempfile.NamedTemporaryFile("w", suffix=".toml", delete=False, encoding="utf-8")
    with handle:
        handle.write(content)
    return handle.name


class ParkourDemoConfigTests(unittest.TestCase):
    """跑酷 demo 只读取环境配置，不创建 LLM 配置。"""

    def setUp(self) -> None:
        """把默认环境配置路径隔离到临时目录。"""
        temporary_directory = tempfile.TemporaryDirectory()
        self.addCleanup(temporary_directory.cleanup)
        root = Path(temporary_directory.name) / ".gymcraft"
        self.root = root
        self.default_environment_path = root / "environment.toml"
        environment_patch = patch(
            "gymcraft.config.DEFAULT_ENVIRONMENT_CONFIG_PATH", self.default_environment_path
        )
        environment_patch.start()
        self.addCleanup(environment_patch.stop)

    def _run_main(self, argv: list[str], environment_config: str | None) -> Any:
        """调用跑酷 main()，写入指定配置并返回 train 收到的 args。"""
        entry: Any = Mock()
        command = ["gymcraft-demo parkour", *argv]
        if environment_config is not None:
            path = write_config(environment_config)
            self.addCleanup(Path(path).unlink, missing_ok=True)
            command.extend(["--environment-config", path])
        with patch.object(parkour_q_learning, "train", entry), patch.object(sys, "argv", command):
            parkour_q_learning.main()
        entry.assert_called_once()
        return entry.call_args.args[0]

    def test_parkour_reads_seed_and_reset_options(self) -> None:
        """跑酷 demo 的 seed 同时用于环境 reset 与 Q-learning RNG。"""
        args = self._run_main(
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
        args = self._run_main(["entity-uuid"], None)
        config = args.config

        self.assertIsNone(config.reset.seed)
        self.assertEqual(0, args.rng_seed)
        self.assertNotIn("max_steps", config.reset_options())
        self.assertEqual("minecraft:stone", config.reset_options()["block"])
        self.assertTrue(self.default_environment_path.is_file())
        self.assertFalse((self.root / "llm.toml").exists())

    def test_parkour_does_not_parse_client_side_max_steps(self) -> None:
        """跑酷 demo 不暴露 --max-steps；步数上限只由 reset.options.max_steps 控制。"""
        args = self._run_main(["entity-uuid"], "[reset.options]\nmax_steps = 512\n")
        self.assertFalse(hasattr(args, "max_steps"))
        self.assertEqual(512, args.config.reset_options()["max_steps"])


if __name__ == "__main__":
    unittest.main()
