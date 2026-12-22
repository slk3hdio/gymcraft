"""隔离进程验证基础客户端不加载 LLM 扩展。"""

import subprocess
import sys
import tempfile
import unittest


# 在全新解释器中执行，避免其他测试预先导入的模块影响结果。
class CoreImportTests(unittest.TestCase):
    """覆盖基础客户端、默认配置与跑酷入口的导入边界。"""

    # 使用临时工作目录，避免读取或覆盖开发者的实际配置。
    def test_core_stays_independent(self) -> None:
        """加载默认配置并编码动作后，扩展模块和配置文件均应保持未加载。"""
        script = """
import sys
from pathlib import Path
import gymcraft
from gymcraft.demos import cli, parkour_q_learning
from gymcraft.gym.action.components.noop_pb2 import ProtoNoop

config = gymcraft.load_environment_config()
assert config == gymcraft.GymCraftConfig()
assert not hasattr(config, "task") and not hasattr(config, "llm")
assert not hasattr(gymcraft, "LLMGymCraftEnv")
assert Path(".gymcraft/environment.toml").is_file() and not Path(".gymcraft/llm.toml").exists()
assert not Path("environment.toml").exists() and not Path("llm.toml").exists()
action = gymcraft.make_action("gymcraft:noop", ProtoNoop())
assert gymcraft.make_step_request("session", action).actions[0] == action
for name in ("gymcraft.llm", "gymcraft_llm", "jinja2", "openai", "dotenv", "mcp"):
    assert name not in sys.modules, name
"""
        with tempfile.TemporaryDirectory() as directory:
            subprocess.run([sys.executable, "-c", script], cwd=directory, check=True)
