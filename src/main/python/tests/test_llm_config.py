"""验证 LLMGymCraftEnv 构造函数对配置对象的解析。"""

from __future__ import annotations

import unittest
from collections.abc import Mapping
from types import SimpleNamespace
from typing import Any

from gymcraft.llm import LLMEnvConfig, LLMGymCraftEnv, chat_completion_text


# 最小底层环境：LLMGymCraftEnv 构造期只读取 action_space_spec。
class _BaseEnv:
    """满足 GymCraftEnvLike 构造期依赖的假环境。"""

    action_space_spec: Any = None

    def reset(
        self,
        *,
        seed: int | None = None,
        options: Mapping[str, Any] | None = None,
    ) -> tuple[Any, dict[str, Any]]:
        """返回空观测与 info。"""
        return {}, {}

    def step(self, action: Any) -> tuple[Any, float, bool, bool, dict[str, Any]]:
        """返回空 step 结果。"""
        return {}, 0.0, False, False, {}

    def close(self) -> None:
        """无资源可释放。"""


# LLMGymCraftEnv 构造测试：LLM 配置同时提供任务与 wrapper 配置。
class LLMGymCraftEnvConfigTests(unittest.TestCase):
    """任务与模型参数应来自 LLM 配置，显式 task 可覆盖。"""

    def test_llm_config_supplies_task_and_history(self) -> None:
        """LLMEnvConfig 同时提供任务与历史容量。"""
        config = LLMEnvConfig(task="config task", history_turns=7)

        env = LLMGymCraftEnv(_BaseEnv(), config)

        self.assertEqual("config task", env.task)
        self.assertEqual(7, env.config.history_turns)
        self.assertEqual(config.completions, env.config.completions)

    def test_explicit_task_overrides_config(self) -> None:
        """显式 task 优先于配置顶层 task。"""
        config = LLMEnvConfig(task="config task")

        env = LLMGymCraftEnv(_BaseEnv(), config, task="explicit task")

        self.assertEqual("explicit task", env.task)

    def test_legacy_task_only_still_works(self) -> None:
        """旧写法 LLMGymCraftEnv(env, task=...) 仍使用默认 LLM 配置。"""
        env = LLMGymCraftEnv(_BaseEnv(), task="legacy task")

        self.assertEqual("legacy task", env.task)
        self.assertEqual(LLMEnvConfig(), env.config)

    def test_missing_task_raises(self) -> None:
        """既无配置任务也无显式任务时抛 ValueError。"""
        with self.assertRaisesRegex(ValueError, "task"):
            LLMGymCraftEnv(_BaseEnv())


# 假 Chat Completions 客户端：记录 create 参数并返回固定文本。
class _FakeCompletionsClient:
    """记录 chat.completions.create 关键字参数的假客户端。"""

    def __init__(self) -> None:
        self.kwargs: dict[str, Any] = {}
        self.chat = SimpleNamespace(completions=self)

    def create(self, **kwargs: Any) -> Any:
        """记录参数并返回带非空文本的最小 completion。"""
        self.kwargs = kwargs
        return SimpleNamespace(
            choices=[SimpleNamespace(message=SimpleNamespace(content="ok"))]
        )


# Chat Completions 封装测试：params/extra_body 应原样进入 create。
class ChatCompletionParamsTests(unittest.TestCase):
    """验证 CompletionsConfig 的参数能透传到 OpenAI SDK。"""

    def test_params_and_extra_body_are_forwarded(self) -> None:
        """temperature/max_tokens 与供应商私有字段分别进入 create 关键字参数。"""
        client = _FakeCompletionsClient()

        text = chat_completion_text(
            client,  # type: ignore[arg-type]
            "test-model",
            [{"role": "user", "content": "hi"}],
            params={"temperature": 0.2, "max_tokens": 64},
            extra_body={"reasoning_effort": "none"},
            max_retries=1,
        )

        self.assertEqual("ok", text)
        self.assertEqual("test-model", client.kwargs["model"])
        self.assertEqual(0.2, client.kwargs["temperature"])
        self.assertEqual(64, client.kwargs["max_tokens"])
        self.assertEqual({"reasoning_effort": "none"}, client.kwargs["extra_body"])

    def test_reserved_params_are_rejected(self) -> None:
        """params 中出现框架管理的键时立即报错，避免 create 关键字冲突。"""
        client = _FakeCompletionsClient()

        with self.assertRaisesRegex(ValueError, "reserved"):
            chat_completion_text(
                client,  # type: ignore[arg-type]
                "test-model",
                [{"role": "user", "content": "hi"}],
                params={"model": "other"},
                max_retries=1,
            )


if __name__ == "__main__":
    unittest.main()
