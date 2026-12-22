"""验证环境 TOML 配置的加载、自动创建、严格校验与对象映射。"""

from __future__ import annotations

import tempfile
import unittest
from contextlib import chdir
from pathlib import Path
from unittest.mock import patch

from gymcraft.config import (
    DEFAULT_ENVIRONMENT_CONFIG_PATH,
    EnvironmentConfig,
    GymCraftConfig,
    ResetConfig,
    load_environment_config,
)

ENVIRONMENT_EXAMPLE_PATH = Path(__file__).resolve().parent.parent / "environment.example.toml"


def write_config(content: str) -> str:
    """把 TOML 文本写入临时文件并返回路径（调用方负责清理）。"""
    handle = tempfile.NamedTemporaryFile("w", suffix=".toml", delete=False, encoding="utf-8")
    with handle:
        handle.write(content)
    return handle.name


class ConfigTestCase(unittest.TestCase):
    """提供从 TOML 文本加载环境配置的辅助方法。"""

    def load_text(self, content: str) -> GymCraftConfig:
        """把文本写入临时 TOML 后按环境配置加载，并在测试结束时删除文件。"""
        path = write_config(content)
        self.addCleanup(Path(path).unlink, missing_ok=True)
        return GymCraftConfig.load(path)


class ExampleTemplateTests(ConfigTestCase):
    """环境示例模板必须与文档声明保持一致。"""

    def test_environment_example_loads_with_documented_values(self) -> None:
        """环境示例应包含连接与 reset options。"""
        config = GymCraftConfig.load(ENVIRONMENT_EXAMPLE_PATH)

        self.assertEqual("localhost:50051", config.environment.address)
        self.assertIsNone(config.environment.entity_uuid)
        self.assertIsNone(config.reset.seed)

        options = config.reset_options()
        self.assertTrue(options["disable_vanilla_ai"])
        self.assertEqual(5, options["max_actions_per_step"])
        self.assertEqual(512, options["max_steps"])
        components = options["components"]
        self.assertEqual({"speed": 1.0}, components["move_to"])
        self.assertEqual({"max_blocks": 8, "max_visited": 1024}, components["interesting_blocks"])

    def test_load_helpers_match_classmethods(self) -> None:
        """便捷函数与类方法的加载结果一致。"""
        self.assertEqual(
            GymCraftConfig.load(ENVIRONMENT_EXAMPLE_PATH),
            load_environment_config(ENVIRONMENT_EXAMPLE_PATH),
        )


class DefaultValueTests(ConfigTestCase):
    """省略的分区与键保持配置类的内置默认。"""

    def test_empty_files_yield_all_defaults(self) -> None:
        """空环境配置文件等价于默认配置。"""
        environment = self.load_text("")

        self.assertEqual(GymCraftConfig(), environment)
        self.assertEqual(EnvironmentConfig(), environment.environment)
        self.assertEqual(ResetConfig(), environment.reset)
        self.assertEqual({}, environment.reset_options())

    def test_omitted_sections_keep_defaults(self) -> None:
        """只给出一个环境分区时其余环境分区保持默认。"""
        config = self.load_text('[environment]\naddress = "example:1234"\n')

        self.assertEqual("example:1234", config.environment.address)
        self.assertEqual(GymCraftConfig().reset, config.reset)

    def test_environment_config_passes_reset_options(self) -> None:
        """环境配置原样保留 reset.options 中的嵌套值。"""
        config = self.load_text(
            "[environment]\n"
            'address = "localhost:50051"\n'
            "[reset.options]\n"
            "disable_vanilla_ai = true\n"
            "max_actions_per_step = 5\n"
            "max_steps = 512\n"
            "[reset.options.components.move_to]\n"
            "speed = 1.0\n"
        )

        self.assertEqual(
            {
                "disable_vanilla_ai": True,
                "max_actions_per_step": 5,
                "max_steps": 512,
                "components": {"move_to": {"speed": 1.0}},
            },
            config.reset_options(),
        )


class DefaultConfigPathTests(ConfigTestCase):
    """省略 path 时使用运行目录下 .gymcraft/environment.toml。"""

    def test_default_paths_point_to_working_directory(self) -> None:
        """默认路径指向进程工作目录下的 .gymcraft。"""
        self.assertEqual(Path(".gymcraft/environment.toml"), DEFAULT_ENVIRONMENT_CONFIG_PATH)

    def test_load_without_paths_reads_default_files(self) -> None:
        """默认文件存在时加载其内容。"""
        environment_path = Path(write_config('[environment]\naddress = "default:1"\n'))
        self.addCleanup(environment_path.unlink, missing_ok=True)

        with patch("gymcraft.config.DEFAULT_ENVIRONMENT_CONFIG_PATH", environment_path):
            config = load_environment_config()

        self.assertEqual("default:1", config.environment.address)

    def test_missing_default_files_are_created_with_valid_templates(self) -> None:
        """默认文件不存在时自动创建，且不生成 llm.toml。"""
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            environment_path = root / ".gymcraft" / "environment.toml"
            llm_path = root / ".gymcraft" / "llm.toml"
            (root / "environment.toml").write_text("invalid TOML", encoding="utf-8")
            with chdir(root):
                config = load_environment_config()

            self.assertTrue(environment_path.is_file())
            self.assertFalse(llm_path.exists())
            self.assertEqual(GymCraftConfig(), config)
            self.assertEqual(config, GymCraftConfig.load(environment_path))

    def test_missing_explicit_files_create_parent_directories(self) -> None:
        """显式路径不存在时创建文件及其父目录。"""
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            config = load_environment_config(root / "nested" / "env.toml")

            self.assertEqual(GymCraftConfig(), config)
            self.assertTrue((root / "nested" / "env.toml").is_file())

    def test_existing_files_are_not_overwritten(self) -> None:
        """自动创建逻辑不得覆盖用户已经写入的配置。"""
        environment_path = Path(write_config('[environment]\naddress = "keep me"\n'))
        self.addCleanup(environment_path.unlink, missing_ok=True)

        config = load_environment_config(environment_path)

        self.assertEqual("keep me", config.environment.address)
        self.assertEqual('[environment]\naddress = "keep me"\n', environment_path.read_text(encoding="utf-8"))


class StrictValidationTests(ConfigTestCase):
    """未知键、类型错误与非法 TOML 均 fail-fast。"""

    def test_unknown_root_key_is_rejected(self) -> None:
        """环境文件的未知顶层键报错。"""
        with self.assertRaisesRegex(ValueError, "unknown_section"):
            self.load_text("unknown_section = 1\n")

    def test_llm_keys_are_rejected(self) -> None:
        """基础环境文件拒绝 task 或 llm 分区。"""
        with self.assertRaisesRegex(ValueError, "task"):
            self.load_text('task = "legacy task"\n')
        with self.assertRaisesRegex(ValueError, "llm"):
            self.load_text("[llm]\nhistory_turns = 7\n")

    def test_unknown_section_key_is_rejected(self) -> None:
        """已知分区内的未知键报错。"""
        with self.assertRaisesRegex(ValueError, "environment"):
            self.load_text("[environment]\nport = 1\n")

    def test_wrong_value_types_are_rejected(self) -> None:
        """字段类型不符（含把布尔当整数）报错并给出路径。"""
        with self.assertRaisesRegex(ValueError, "environment.address"):
            self.load_text("[environment]\naddress = 1\n")
        with self.assertRaisesRegex(ValueError, "reset.seed"):
            self.load_text("[reset]\nseed = true\n")

    def test_reset_options_shape_is_validated(self) -> None:
        """reset.options 及其 components 必须是表，组件参数值必须可序列化。"""
        with self.assertRaisesRegex(ValueError, "reset.options"):
            self.load_text("[reset]\noptions = 1\n")
        with self.assertRaisesRegex(ValueError, "reset.options.components"):
            self.load_text("[reset.options]\ncomponents = 1\n")
        with self.assertRaisesRegex(ValueError, "reset.options.components.move_to"):
            self.load_text("[reset.options.components]\nmove_to = 1\n")
        with self.assertRaisesRegex(ValueError, "reset.options.when"):
            self.load_text("[reset.options]\nwhen = 2024-01-01\n")

    def test_malformed_toml_reports_path(self) -> None:
        """环境文件的 TOML 语法错误转为带文件路径的 ValueError。"""
        with self.assertRaisesRegex(ValueError, "不是合法 TOML"):
            self.load_text("address = [\n")

    def test_missing_file_raises_file_not_found(self) -> None:
        """直接类方法读取缺失文件时保持 FileNotFoundError。"""
        missing = Path(tempfile.gettempdir()) / "gymcraft-config-does-not-exist.toml"
        with self.assertRaises(FileNotFoundError):
            GymCraftConfig.load(missing)


class ResetOptionsTests(ConfigTestCase):
    """reset.options 内容原样透传，且返回深拷贝。"""

    def test_unknown_options_pass_through(self) -> None:
        """未知顶层键、数组与嵌套 components 都原样保留。"""
        config = self.load_text(
            "[reset.options]\n"
            "max_steps = 8\n"
            "future_unknown = [1, 2]\n"
            "components = { move_to = { speed = 1.5 } }\n"
        )

        self.assertEqual(
            {
                "max_steps": 8,
                "future_unknown": [1, 2],
                "components": {"move_to": {"speed": 1.5}},
            },
            config.reset_options(),
        )

    def test_reset_options_returns_deep_copy(self) -> None:
        """修改返回值的嵌套内容不影响配置对象。"""
        config = self.load_text("[reset.options.components.move_to]\nspeed = 1.0\n")

        options = config.reset_options()
        options["components"]["move_to"]["speed"] = 9.0
        options["components"]["new_component"] = {"radius": 3}

        self.assertEqual({"components": {"move_to": {"speed": 1.0}}}, config.reset_options())

    def test_namespaced_component_ids_are_preserved(self) -> None:
        """带冒号的组件 ID 在 TOML 中用引号书写，加载后原样保留。"""
        config = self.load_text('[reset.options.components."gymcraft:move_to"]\nspeed = 1.0\n')

        self.assertEqual({"gymcraft:move_to": {"speed": 1.0}}, config.reset_options()["components"])


if __name__ == "__main__":
    unittest.main()
