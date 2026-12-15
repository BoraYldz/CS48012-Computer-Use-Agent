"""Per-role model configuration: <ROLE>_* settings, parent fallback (files/sheet -> worker,
reflector -> critic -> LLM_*), and Ollama-only request fields. No LLM is called."""
import unittest
from unittest import mock

from agent import runtime
from agent.runtime import model, model_role, role_setting

OLLAMA = "http://localhost:11434/v1"
OPENAI = "https://api.openai.com/v1"


def env(**values):
    return mock.patch.dict("os.environ", values, clear=True)


def key(client) -> str:
    return client.openai_api_key.get_secret_value()


class RoleSettingTests(unittest.TestCase):
    def test_global_defaults(self):
        with env():
            m = model("worker")
        self.assertEqual((m.model_name, m.openai_api_base, key(m)), ("qwen3:8b", OLLAMA, "ollama"))

    def test_child_roles_fall_back_to_parent_then_global(self):
        with env(LLM_BASE_URL=OLLAMA, DEFAULT_MODEL="base", WORKER_MODEL="w", CRITIC_MODEL="c"):
            self.assertEqual(model("files").model_name, "w")
            self.assertEqual(model("sheet").model_name, "w")
            self.assertEqual(model("reflector").model_name, "c")
            self.assertEqual(model("planner").model_name, "base")
        with env(DEFAULT_MODEL="base"):
            self.assertEqual(model("reflector").model_name, "base")

    def test_child_role_overrides_only_what_it_sets(self):
        with env(WORKER_MODEL="w", WORKER_BASE_URL="http://other:11434/v1", SHEET_MODEL="s"):
            sheet, files = model("sheet"), model("files")
        self.assertEqual((sheet.model_name, sheet.openai_api_base), ("s", "http://other:11434/v1"))
        self.assertEqual(files.model_name, "w")

    def test_blank_value_counts_as_unset(self):
        with env(WORKER_MODEL="w", FILES_MODEL="  "):
            self.assertEqual(role_setting("files", "MODEL"), "w")

    def test_model_role_keeps_parent_name_without_own_settings(self):
        with env(WORKER_MODEL="w", CRITIC_MODEL="c"):
            self.assertEqual([model_role(r) for r in ("files", "sheet", "reflector", "planner")],
                             ["worker", "worker", "critic", "planner"])
        with env(SHEET_MODEL="s", REFLECTOR_BASE_URL=OPENAI):
            self.assertEqual([model_role(r) for r in ("files", "sheet", "reflector")],
                             ["worker", "sheet", "reflector"])


class EndpointTests(unittest.TestCase):
    TARGET = dict(LLM_BASE_URL=OLLAMA, LLM_API_KEY="ollama", DEFAULT_MODEL="qwen3:8b",
                  PLANNER_MODEL="gpt-5.4", PLANNER_BASE_URL=OPENAI, PLANNER_API_KEY="sk-test",
                  PLANNER_REASONING_EFFORT="low", PLANNER_MAX_TOKENS="16000")

    def test_openai_planner_gets_its_own_endpoint_key_and_effort(self):
        with env(**self.TARGET):
            planner = model("planner")
        self.assertEqual((planner.model_name, planner.openai_api_base, key(planner)),
                         ("gpt-5.4", OPENAI, "sk-test"))
        self.assertEqual((planner.max_tokens, planner.reasoning_effort), (16000, "low"))
        self.assertFalse(planner.extra_body)        # no Ollama-only fields to OpenAI

    def test_planner_key_never_reaches_ollama_roles(self):
        with env(**self.TARGET):
            for role in ("worker", "files", "sheet", "critic", "reflector"):
                m = model(role)
                self.assertEqual((m.openai_api_base, key(m)), (OLLAMA, "ollama"), role)

    def test_ollama_gets_thinking_switch_and_cap_but_no_effort(self):
        with env(WORKER_MAX_TOKENS="900", WORKER_REASONING_EFFORT="high"):
            m = model("files")
        self.assertEqual(m.extra_body, {"max_tokens": 900, "reasoning_effort": "none"})
        self.assertIsNone(m.reasoning_effort)

    def test_planner_default_cap(self):
        with env():
            self.assertEqual(model("planner").max_tokens, 4000)
            self.assertIsNone(model("worker").max_tokens)

    def test_planner_retry_and_timeout_budgets(self):
        with env():
            self.assertEqual(model("planner", max_tokens=12000).max_tokens, 12000)
            self.assertEqual(runtime.planner_retry_tokens(), 8000)
            self.assertEqual(runtime.planner_retry_tokens(after_timeout=True), 3000)
            self.assertEqual(runtime.planner_timeout(4000), 245.0)
            self.assertEqual(runtime.planner_timeout(8000), 445.0)
        with env(PLANNER_TIMEOUT_SECONDS="60"):
            self.assertEqual(runtime.planner_timeout(8000), 60.0)

    def test_structured_output_uses_tool_calling_off_ollama(self):
        seen = []

        class Fake:
            def __init__(self, base):
                self.openai_api_base = base

            def with_structured_output(self, schema, include_raw, **kwargs):
                seen.append(kwargs)

        runtime.structured(Fake(OPENAI), dict)
        runtime.structured(Fake(OLLAMA), dict)
        runtime.structured(object.__new__(type("NoBase", (), {"with_structured_output":
                                                              Fake.with_structured_output})), dict)
        self.assertEqual(seen, [{"method": "function_calling"}, {}, {}])

    def test_unload_only_targets_ollama_models(self):
        posted = []
        with env(**self.TARGET, SHEET_MODEL="qwen3:4b"), \
                mock.patch.object(runtime.httpx, "post", lambda url, json, timeout: posted.append(json["model"])):
            runtime.unload_models()
        self.assertEqual(sorted(posted), ["qwen3:4b", "qwen3:8b"])


if __name__ == "__main__":
    unittest.main()
