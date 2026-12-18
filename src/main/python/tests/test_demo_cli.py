"""验证安装包内置演示的统一命令行入口。"""

from __future__ import annotations

import sys
import unittest
from types import SimpleNamespace
from unittest.mock import Mock, patch

from gymcraft.demos import cli


# 验证演示名称到模块的分发以及剩余参数的透明转交。
class DemoCliTests(unittest.TestCase):
    """覆盖 gymcraft-demo 的命令选择与参数转发契约。"""

    def test_dispatches_selected_demo_with_remaining_arguments(self) -> None:
        """所选演示应收到除演示名称外的全部原始参数。"""
        entrypoint = Mock()
        module = SimpleNamespace(main=entrypoint)
        argv = ["gymcraft-demo", "parkour", "agent-uuid", "--episodes", "3"]

        with patch.object(sys, "argv", argv), patch.object(
            cli.importlib,
            "import_module",
            return_value=module,
        ) as importer:
            cli.main()
            forwarded_argv = list(sys.argv)

        importer.assert_called_once_with("gymcraft.demos.parkour_q_learning")
        entrypoint.assert_called_once_with()
        self.assertEqual(
            ["gymcraft-demo parkour", "agent-uuid", "--episodes", "3"],
            forwarded_argv,
        )


    # 两个入口都在加载可选模块前捕获依赖缺失，给出与命令对应的安装方式。
    def test_missing_optional_dependencies_report_install_command(self) -> None:
        """缺少模型 SDK 时，分别引导安装对应的扩展。"""
        error = ModuleNotFoundError(name="openai")
        with patch.object(cli.importlib, "import_module", side_effect=error):
            with patch.object(sys, "argv", ["gymcraft-demo", "llm-chat"]):
                with self.assertRaisesRegex(SystemExit, r"gymcraft\[llm\]"):
                    cli.main()
            with self.assertRaisesRegex(SystemExit, r"gymcraft\[mcp\]"):
                cli.mcp_main()

    # 内部模块拼写或打包错误应保留原异常。
    def test_unrelated_import_errors_propagate(self) -> None:
        """不能把未知模块错误误报为缺少可选依赖。"""
        error = ModuleNotFoundError(name="gymcraft.llm.internal")
        with patch.object(cli.importlib, "import_module", side_effect=error):
            with self.assertRaises(ModuleNotFoundError):
                cli.mcp_main()


if __name__ == "__main__":
    unittest.main()
