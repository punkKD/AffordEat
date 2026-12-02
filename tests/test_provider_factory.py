import os
import sys
import tempfile
import unittest
from pathlib import Path
from types import SimpleNamespace

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from AI.ai_provider_error import AIProviderError
from AI.gemini_provider import GeminiProvider
from AI.openai_compatible_provider import OpenAICompatibleProvider
from AI.openai_compatible_vision_provider import OpenAICompatibleVisionProvider
from AI.provider_chain import ProviderChain
from AI.provider_factory import (ProviderConfigError, build_text_providers,
                                 build_vision_providers, load_provider_config)

PROJECT_DIR = Path(__file__).resolve().parents[1]

OPENROUTER = {"name": "OpenRouter", "type": "openai", "base_url": "https://openrouter.ai/api/v1",
              "api_key_env": "OPENROUTER_API_KEY", "model": "default/model",
              "model_env": "OPENROUTER_MODEL", "json_mode": True}
GEMINI = {"name": "Gemini", "type": "gemini", "api_key_env": "GEMINI_API_KEY",
          "model": "gemini-x"}
LOCAL = {"name": "Local", "type": "openai", "base_url": "http://localhost:11434/v1",
         "model": "qwen2.5:7b"}


class ProviderFactoryTests(unittest.TestCase):
    def test_builds_only_providers_whose_key_is_set_in_order(self):
        providers = build_text_providers([OPENROUTER, GEMINI], env={"GEMINI_API_KEY": "g"})
        self.assertEqual([p.name for p in providers], ["Gemini"])
        self.assertIsInstance(providers[0], GeminiProvider)

        both = build_text_providers([OPENROUTER, GEMINI],
                                    env={"GEMINI_API_KEY": "g", "OPENROUTER_API_KEY": "o"})
        self.assertEqual([p.name for p in both], ["OpenRouter", "Gemini"])
        self.assertIsInstance(both[0], OpenAICompatibleProvider)
        self.assertEqual(both[0].base_url, "https://openrouter.ai/api/v1")

    def test_model_env_overrides_the_default_model(self):
        env = {"OPENROUTER_API_KEY": "o", "OPENROUTER_MODEL": "meta-llama/llama-4-scout"}
        provider = build_text_providers([OPENROUTER], env=env)[0]
        self.assertEqual(provider.get_model_name(), "meta-llama/llama-4-scout")
        self.assertEqual(build_text_providers([OPENROUTER], env={"OPENROUTER_API_KEY": "o"})[0]
                         .get_model_name(), "default/model")

    def test_local_server_needs_no_key_and_disabled_entries_are_skipped(self):
        providers = build_text_providers([LOCAL, {**LOCAL, "name": "Off", "enabled": False}],
                                         env={})
        self.assertEqual([p.name for p in providers], ["Local"])
        self.assertTrue(providers[0].get_api_key())

    def test_invalid_entries_raise_clear_errors(self):
        env = {"K": "key"}
        with self.assertRaises(ProviderConfigError):
            build_text_providers([{"name": "X", "type": "unknown", "api_key_env": "K",
                                   "model": "m"}], env=env)
        with self.assertRaises(ProviderConfigError):
            build_text_providers([{"name": "X", "type": "openai", "api_key_env": "K",
                                   "model": "m"}], env=env)          # no base_url
        with self.assertRaises(ProviderConfigError):
            build_text_providers([{**LOCAL, "model": ""}], env={})   # no model
        with self.assertRaises(ProviderConfigError):
            build_text_providers([{**LOCAL, "tools": [{"type": "browser_search"}]}], env={})
        with self.assertRaises(ProviderConfigError):
            build_vision_providers([{**LOCAL, "box_format": "sideways"}], env={})

    def test_vision_providers_keep_their_box_format(self):
        vision = build_vision_providers([{**LOCAL, "box_format": "xyxy_pixels"}], env={})
        self.assertIsInstance(vision[0], OpenAICompatibleVisionProvider)
        self.assertEqual(vision[0].box_format, "xyxy_pixels")

    def test_bundled_config_file_is_valid(self):
        config = load_provider_config(PROJECT_DIR / "ai_providers.toml")
        env = {"OPENROUTER_API_KEY": "o", "GROQ_API_KEY": "q", "GEMINI_API_KEY": "g"}
        planners = build_text_providers(config["meal_planner"], env=env)
        self.assertEqual([p.name for p in planners], ["Gemini", "Groq", "OpenRouter"])
        self.assertEqual(len(build_text_providers(config["message_reader"], env=env)), 3)
        self.assertEqual(len(build_vision_providers(config["vision"], env=env)), 2)
        self.assertEqual(build_text_providers(config["meal_planner"], env={}), [])

    def test_missing_or_broken_config_file_raises(self):
        with tempfile.TemporaryDirectory() as folder:
            with self.assertRaises(ProviderConfigError):
                load_provider_config(Path(folder) / "missing.toml")
            broken = Path(folder) / "broken.toml"
            broken.write_text("[[meal_planner]\nname = ", encoding="utf-8")
            with self.assertRaises(ProviderConfigError):
                load_provider_config(broken)


# a stand-in for the openai.OpenAI client, recording each request
class FakeOpenAIClient:
    def __init__(self, text="{}"):
        self.requests = []
        reply = SimpleNamespace(choices=[SimpleNamespace(message=SimpleNamespace(content=text))],
                                output_text=text)
        record = lambda **settings: (self.requests.append(settings), reply)[1]
        self.chat = SimpleNamespace(completions=SimpleNamespace(create=record))
        self.responses = SimpleNamespace(create=record)


class OpenAICompatibleProviderTests(unittest.TestCase):
    def test_chat_request_asks_for_json_when_json_mode_is_on(self):
        client = FakeOpenAIClient('{"meals": []}')
        provider = OpenAICompatibleProvider("m", "k", base_url="u", json_mode=True, client=client)
        self.assertEqual(provider.get_response("hi"), '{"meals": []}')
        self.assertEqual(client.requests[0]["messages"], [{"role": "user", "content": "hi"}])
        self.assertEqual(client.requests[0]["response_format"], {"type": "json_object"})

    def test_responses_request_sends_server_side_tools(self):
        client = FakeOpenAIClient("answer")
        provider = OpenAICompatibleProvider("m", "k", base_url="u", api="responses",
                                            tools=[{"type": "browser_search"}], client=client)
        self.assertEqual(provider.get_response("hi"), "answer")
        self.assertEqual(client.requests[0]["tools"], [{"type": "browser_search"}])

    def test_vision_request_sends_the_image_as_a_data_url(self):
        client = FakeOpenAIClient("[]")
        provider = OpenAICompatibleVisionProvider("m", "k", base_url="u", client=client)
        self.assertEqual(provider.analyse_image(b"jpeg-bytes", "image/jpeg", "find food"), "[]")
        content = client.requests[0]["messages"][0]["content"]
        self.assertEqual(content[0], {"type": "text", "text": "find food"})
        self.assertTrue(content[1]["image_url"]["url"].startswith("data:image/jpeg;base64,"))


class FakeTextProvider:
    def __init__(self, name, reply=None, error=None):
        self.name = name
        self.reply, self.error = reply, error

    def get_response(self, prompt):
        if self.error:
            raise self.error
        return self.reply


class ProviderChainTests(unittest.TestCase):
    def test_returns_first_usable_answer(self):
        chain = ProviderChain([FakeTextProvider("a", error=AIProviderError("down")),
                               FakeTextProvider("b", "  "),
                               FakeTextProvider("c", "answer")])
        self.assertEqual(chain.get_response("q"), "answer")

    def test_raises_when_every_provider_fails(self):
        with self.assertRaises(AIProviderError):
            ProviderChain([FakeTextProvider("a", error=AIProviderError("down"))]).get_response("q")
        with self.assertRaises(AIProviderError):
            ProviderChain([]).get_response("q")


class BackupKeyTests(unittest.TestCase):
    ENTRY = {**GEMINI, "backup_key_envs": ["GEMINI_API_KEY_2", "GEMINI_API_KEY_3"]}

    def test_each_backup_key_that_is_set_becomes_the_next_provider(self):
        providers = build_text_providers(
            [self.ENTRY, OPENROUTER],
            env={"GEMINI_API_KEY": "g1", "GEMINI_API_KEY_3": "g3", "OPENROUTER_API_KEY": "o"})
        self.assertEqual([p.name for p in providers], ["Gemini", "Gemini (key 3)", "OpenRouter"])
        self.assertEqual([p.service for p in providers], ["Gemini", "Gemini", "OpenRouter"])
        self.assertEqual(providers[1].get_api_key(), "g3")

    def test_backup_key_alone_still_works(self):
        providers = build_text_providers([self.ENTRY], env={"GEMINI_API_KEY_2": "g2"})
        self.assertEqual([p.name for p in providers], ["Gemini (key 2)"])

    def test_rate_limit_tries_the_backup_key(self):
        first = FakeTextProvider("Gemini", error=AIProviderError("429 RESOURCE_EXHAUSTED"))
        backup = FakeTextProvider("Gemini (key 2)", "from key 2")
        backup.service = first.service = "Gemini"
        self.assertEqual(ProviderChain([first, backup]).get_response("q"), "from key 2")

    def test_overloaded_service_skips_its_other_keys(self):
        first = FakeTextProvider("Gemini", error=AIProviderError("503 UNAVAILABLE overloaded"))
        backup = FakeTextProvider("Gemini (key 2)", "never asked")
        backup.service = first.service = "Gemini"
        groq = FakeTextProvider("Groq", "from groq")
        self.assertEqual(ProviderChain([first, backup, groq]).get_response("q"), "from groq")

    def test_switches_are_reported(self):
        from AI.ai_provider_error import try_in_order
        switches = []
        first = FakeTextProvider("Gemini", error=AIProviderError("503 UNAVAILABLE"))
        backup = FakeTextProvider("Gemini (key 2)", "x")
        backup.service = first.service = "Gemini"
        groq = FakeTextProvider("Groq", "from groq")
        answer, errors = try_in_order([first, backup, groq], lambda p: p.get_response("q"),
                                      lambda failed, upcoming: switches.append((failed, upcoming)))
        self.assertEqual(answer, "from groq")
        self.assertEqual(switches, [("Gemini", "Groq")])
        self.assertEqual(len(errors), 1)


if __name__ == "__main__":
    unittest.main()
