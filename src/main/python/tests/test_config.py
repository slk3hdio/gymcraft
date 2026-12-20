"""验证环境与 LLM TOML 配置的加载、自动创建、严格校验与对象映射。"""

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
from gymcraft.llm import CompletionsConfig, LLMEnvConfig, RenderConfig, load_llm_config
from gymcraft.llm.config import DEFAULT_LLM_CONFIG_PATH

# 仓库内置示例模板；保持两类模板可加载是契约的一部分。
ENVIRONMENT_EXAMPLE_PATH = Path(__file__).resolve().parent.parent / "environment.example.toml"
LLM_EXAMPLE_PATH = Path(__file__).resolve().parent.parent / "llm.example.toml"


def write_config(content: str) -> str:
    """把 TOML 文本写入临时文件并返回路径（调用方负责清理）。"""
    handle = tempfile.NamedTemporaryFile("w", suffix=".toml", delete=False, encoding="utf-8")
    with handle:
        handle.write(content)
    return handle.name


# 配置测试基类：统一管理临时文件清理与两类文本加载。
class ConfigTestCase(unittest.TestCase):
    """提供从 TOML 文本加载环境或 LLM 配置的辅助方法。"""

    def load_text(self, content: str) -> GymCraftConfig:
        """把文本写入临时 TOML 后按环境配置加载，并在测试结束时删除文件。"""
        path = write_config(content)
        self.addCleanup(Path(path).unlink, missing_ok=True)
        return GymCraftConfig.load(path)

    def load_llm_text(self, content: str) -> LLMEnvConfig:
        """把文本写入临时 TOML 后按 LLM 配置加载，并在测试结束时删除文件。"""
        path = write_config(content)
        self.addCleanup(Path(path).unlink, missing_ok=True)
        return LLMEnvConfig.load(path)


# 覆盖两个示例模板的可加载性与关键取值。
class ExampleTemplateTests(ConfigTestCase):
    """示例模板必须与文档声明保持一致，且能映射到配置类。"""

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

    def test_llm_example_maps_config_classes(self) -> None:
        """LLM 示例的根标量、[render] 与 [completions] 应直接构造配置类。"""
        config = LLMEnvConfig.load(LLM_EXAMPLE_PATH)

        self.assertIn("iron pickaxe", config.task or "")
        self.assertIsInstance(config, LLMEnvConfig)
        self.assertIsInstance(config.render, RenderConfig)
        self.assertEqual(500, config.history_turns)
        self.assertEqual(10.0, config.default_timeout_seconds)
        self.assertEqual(60.0, config.max_timeout_seconds)
        self.assertEqual(2, config.max_invalid_retries)
        self.assertEqual(2, config.render.float_precision)
        self.assertEqual(
            ("last_actions", "gymcraft:chat", "gymcraft:health_log"),
            config.render.feedback_fields,
        )
        self.assertEqual("https://api.deepseek.com", config.completions.base_url)
        self.assertEqual("deepseek-v4-flash", config.completions.model)
        self.assertEqual({"temperature": 0.2, "max_tokens": 4096}, config.completions.params)
        self.assertEqual({"reasoning_effort": "none"}, config.completions.extra_body)
        self.assertEqual(3, config.completions.max_retries)
        self.assertEqual(1.0, config.completions.retry_delay)

    def test_load_helpers_match_classmethods(self) -> None:
        """两个便捷函数与对应类方法的加载结果一致。"""
        self.assertEqual(
            GymCraftConfig.load(ENVIRONMENT_EXAMPLE_PATH),
            load_environment_config(ENVIRONMENT_EXAMPLE_PATH),
        )
        self.assertEqual(LLMEnvConfig.load(LLM_EXAMPLE_PATH), load_llm_config(LLM_EXAMPLE_PATH))


# 覆盖空文件与省略分区的默认回退。
class DefaultValueTests(ConfigTestCase):
    """省略的分区与键必须保持配置类的内置默认。"""

    def test_empty_files_yield_all_defaults(self) -> None:
        """空环境及 LLM 配置文件应分别等价于对应默认配置。"""
        environment = self.load_text("")
        llm = self.load_llm_text("")

        self.assertEqual(GymCraftConfig(), environment)
        self.assertIsNone(llm.task)
        self.assertEqual(EnvironmentConfig(), environment.environment)
        self.assertEqual(ResetConfig(), environment.reset)
        self.assertEqual(LLMEnvConfig(), llm)
        self.assertEqual(CompletionsConfig(), llm.completions)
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


# 覆盖双默认路径、缺失自动创建与已有文件保留。
class DefaultConfigPathTests(ConfigTestCase):
    """省略 path 时应使用运行目录下 .gymcraft 中的环境与 LLM 配置。"""

    def test_default_paths_point_to_working_directory(self) -> None:
        """两个相对路径均指向进程工作目录下的 .gymcraft。"""
        self.assertEqual(Path(".gymcraft/environment.toml"), DEFAULT_ENVIRONMENT_CONFIG_PATH)
        self.assertEqual(Path(".gymcraft/llm.toml"), DEFAULT_LLM_CONFIG_PATH)

    def test_load_without_paths_reads_default_files(self) -> None:
        """两个默认文件存在时应分别加载各自内容。"""
        environment_path = Path(
            write_config('[environment]\naddress = "default:1"\n')
        )
        llm_path = Path(write_config('task = "default task"\n[completions]\nmodel = "default-model"\n'))
        self.addCleanup(environment_path.unlink, missing_ok=True)
        self.addCleanup(llm_path.unlink, missing_ok=True)

        with (
            patch("gymcraft.config.DEFAULT_ENVIRONMENT_CONFIG_PATH", environment_path),
            patch("gymcraft.llm.config.DEFAULT_LLM_CONFIG_PATH", llm_path),
        ):
            config = load_environment_config()
            llm = load_llm_config()

        self.assertEqual("default task", llm.task)
        self.assertEqual("default:1", config.environment.address)
        self.assertEqual("default-model", llm.completions.model)

    def test_missing_default_files_are_created_with_valid_templates(self) -> None:
        """默认文件不存在时自动创建，生成内容可立即解析为默认配置。"""
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            environment_path = root / ".gymcraft" / "environment.toml"
            llm_path = root / ".gymcraft" / "llm.toml"
            # 切换到新的运行目录后，旧目录布局中的文件不应再参与默认加载。
            (root / "environment.toml").write_text("invalid TOML", encoding="utf-8")
            (root / "llm.toml").write_text("invalid TOML", encoding="utf-8")
            with chdir(root):
                config = load_environment_config()
                self.assertFalse(llm_path.exists())
                llm = load_llm_config()

            self.assertTrue(environment_path.is_file())
            self.assertTrue(llm_path.is_file())
            self.assertEqual(GymCraftConfig(), config)
            self.assertEqual(config, GymCraftConfig.load(environment_path))
            self.assertEqual(LLMEnvConfig(), llm)
            self.assertEqual(llm, LLMEnvConfig.load(llm_path))

    def test_missing_explicit_files_create_parent_directories(self) -> None:
        """显式路径不存在时同样创建文件及其父目录。"""
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            llm = load_llm_config(root / "other" / "model.toml")
            self.assertEqual(LLMEnvConfig(), llm)
            self.assertFalse((root / "nested").exists())
            config = load_environment_config(root / "nested" / "env.toml")

            self.assertEqual(GymCraftConfig(), config)
            self.assertTrue((root / "nested" / "env.toml").is_file())
            self.assertTrue((root / "other" / "model.toml").is_file())

    def test_existing_files_are_not_overwritten(self) -> None:
        """自动创建逻辑不得覆盖用户已经写入的配置。"""
        environment_path = Path(write_config('[environment]\naddress = "keep me"\n'))
        llm_path = Path(write_config("history_turns = 7\n"))
        self.addCleanup(environment_path.unlink, missing_ok=True)
        self.addCleanup(llm_path.unlink, missing_ok=True)

        config = load_environment_config(environment_path)
        llm = load_llm_config(llm_path)

        self.assertEqual("keep me", config.environment.address)
        self.assertEqual(7, llm.history_turns)
        self.assertEqual('[environment]\naddress = "keep me"\n', environment_path.read_text(encoding="utf-8"))
        self.assertEqual("history_turns = 7\n", llm_path.read_text(encoding="utf-8"))


# 覆盖未知键、类型错误与非法 TOML 的报错。
class StrictValidationTests(ConfigTestCase):
    """两类配置均须 fail-fast，错误消息包含字段路径。"""

    def test_unknown_root_key_is_rejected(self) -> None:
        """环境及 LLM 文件的未知顶层键均应报错。"""
        with self.assertRaisesRegex(ValueError, "unknown_section"):
            self.load_text("unknown_section = 1\n")
        with self.assertRaisesRegex(ValueError, "unknown_section"):
            self.load_llm_text("unknown_section = 1\n")

    def test_sections_cannot_be_mixed_between_files(self) -> None:
        """环境文件拒绝 llm 分区，LLM 文件拒绝 environment 分区。"""
        with self.assertRaisesRegex(ValueError, "task"):
            self.load_text('task = "legacy task"\n')
        with self.assertRaisesRegex(ValueError, "llm"):
            self.load_text("[llm]\nhistory_turns = 7\n")
        with self.assertRaisesRegex(ValueError, "environment"):
            self.load_llm_text('[environment]\naddress = "example:1"\n')

    def test_unknown_section_key_is_rejected(self) -> None:
        """已知分区内的未知键应报错。"""
        with self.assertRaisesRegex(ValueError, "environment"):
            self.load_text("[environment]\nport = 1\n")
        with self.assertRaisesRegex(ValueError, "render"):
            self.load_llm_text("[render]\nmax_blocks = 1\n")
        with self.assertRaisesRegex(ValueError, "completions"):
            self.load_llm_text("[completions]\ntimeout = 1\n")

    def test_wrong_value_types_are_rejected(self) -> None:
        """字段类型不符（含把布尔当整数）应报错并给出路径。"""
        with self.assertRaisesRegex(ValueError, "environment.address"):
            self.load_text("[environment]\naddress = 1\n")
        with self.assertRaisesRegex(ValueError, "reset.seed"):
            self.load_text("[reset]\nseed = true\n")
        with self.assertRaisesRegex(ValueError, "history_turns"):
            self.load_llm_text("history_turns = true\n")
        with self.assertRaisesRegex(ValueError, "max_timeout_seconds"):
            self.load_llm_text('max_timeout_seconds = "60"\n')
        with self.assertRaisesRegex(ValueError, "completions.max_retries"):
            self.load_llm_text("[completions]\nmax_retries = true\n")
        with self.assertRaisesRegex(ValueError, "task"):
            self.load_llm_text("task = 3\n")
        with self.assertRaisesRegex(ValueError, "task"):
            self.load_llm_text('task = "   "\n')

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

    def test_completions_shape_is_validated(self) -> None:
        """completions.params/extra_body 必须是可序列化的表。"""
        with self.assertRaisesRegex(ValueError, "completions.params"):
            self.load_llm_text("[completions]\nparams = 1\n")
        with self.assertRaisesRegex(ValueError, "completions.extra_body"):
            self.load_llm_text("[completions]\nextra_body = 1\n")
        with self.assertRaisesRegex(ValueError, "completions.params.when"):
            self.load_llm_text("[completions.params]\nwhen = 2024-01-01\n")

    def test_completions_values_are_validated(self) -> None:
        """保留键、空模型名与非法重试参数应报错。"""
        with self.assertRaisesRegex(ValueError, "reserved"):
            self.load_llm_text('[completions.params]\nmodel = "x"\n')
        with self.assertRaisesRegex(ValueError, "model"):
            self.load_llm_text('[completions]\nmodel = "  "\n')
        with self.assertRaisesRegex(ValueError, "max_retries"):
            self.load_llm_text("[completions]\nmax_retries = 0\n")
        with self.assertRaisesRegex(ValueError, "retry_delay"):
            self.load_llm_text("[completions]\nretry_delay = -1.0\n")

    def test_invalid_feedback_field_is_rejected_by_render_config(self) -> None:
        """非法反馈字段名由 RenderConfig 校验并报错。"""
        with self.assertRaisesRegex(ValueError, "feedback_fields"):
            self.load_llm_text('[render]\nfeedback_fields = ["gymcraft:not_a_field"]\n')

    def test_malformed_toml_reports_path(self) -> None:
        """两类文件的 TOML 语法错误均应转为带文件路径的 ValueError。"""
        with self.assertRaisesRegex(ValueError, "不是合法 TOML"):
            self.load_text("task = [\n")
        with self.assertRaisesRegex(ValueError, "不是合法 TOML"):
            self.load_llm_text("history_turns = [\n")

    def test_missing_file_raises_file_not_found(self) -> None:
        """直接类方法读取缺失文件时保持 FileNotFoundError。"""
        missing = Path(tempfile.gettempdir()) / "gymcraft-config-does-not-exist.toml"
        with self.assertRaises(FileNotFoundError):
            GymCraftConfig.load(missing)
        with self.assertRaises(FileNotFoundError):
            LLMEnvConfig.load(missing)


# 覆盖 reset options 的开放透传与副本语义。
class ResetOptionsTests(ConfigTestCase):
    """reset.options 内容原样透传，且返回深拷贝。"""

    def test_unknown_options_pass_through(self) -> None:
        """未知顶层键、数组与嵌套 components 都应原样保留。"""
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


# 覆盖 Chat Completions 参数的开放透传。
class CompletionsConfigTests(ConfigTestCase):
    """completions.params 应保留任意 create 参数。"""

    def test_request_params_and_extra_body_pass_through(self) -> None:
        """temperature/top_p 与供应商私有字段分别进入 params/extra_body。"""
        config = self.load_llm_text(
            "[completions.params]\n"
            "temperature = 0.7\n"
            "top_p = 0.9\n"
            "[completions.extra_body]\n"
            'reasoning_effort = "none"\n'
        )

        self.assertEqual({"temperature": 0.7, "top_p": 0.9}, config.completions.params)
        self.assertEqual({"reasoning_effort": "none"}, config.completions.extra_body)

    def test_nested_extra_body_is_preserved(self) -> None:
        """extra_body 允许嵌套表（如 thinking = { type = "disabled" }）。"""
        config = self.load_llm_text('[completions.extra_body.thinking]\ntype = "disabled"\n')

        self.assertEqual({"thinking": {"type": "disabled"}}, config.completions.extra_body)


if __name__ == "__main__":
    unittest.main()
