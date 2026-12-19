import tempfile
import unittest
from pathlib import Path

from luice.config import Settings, read_env_file


class ConfigTest(unittest.TestCase):
    def test_providers_are_numbered_and_skip_missing_keys(self):
        s = Settings.from_env({
            "LLM_1_API_KEY": "k1", "LLM_1_BASE_URL": "https://a.example/v1/", "LLM_1_MODEL": "m1",
            "LLM_2_BASE_URL": "https://b.example", "LLM_2_MODEL": "m2",  # no key: skipped
            "LLM_3_API_KEY": "k3", "LLM_3_BASE_URL": "https://c.example", "LLM_3_MODEL": "m3",
            "LLM_3_NAME": "third",
        })
        self.assertEqual([p.name for p in s.providers], ["provider-1", "third"])
        self.assertEqual(s.providers[0].base_url, "https://a.example/v1")  # trailing slash removed

    def test_provider_missing_model_is_an_error(self):
        with self.assertRaises(ValueError):
            Settings.from_env({"LLM_1_API_KEY": "k", "LLM_1_BASE_URL": "https://a.example"})

    def test_defaults(self):
        s = Settings.from_env({})
        self.assertEqual((s.providers, s.db_path, s.timezone, s.llm_timeout), ((), "luice.db", "UTC", 45.0))

    def test_env_file(self):
        with tempfile.TemporaryDirectory() as d:
            path = Path(d) / ".env"
            path.write_text('# note\nA=1\nB = "two words"\nbad line\nC=\'x\'\n')
            self.assertEqual(read_env_file(path), {"A": "1", "B": "two words", "C": "x"})
            self.assertEqual(read_env_file(Path(d) / "missing"), {})


if __name__ == "__main__":
    unittest.main()


class SecretsTest(unittest.TestCase):
    def test_secrets_are_not_in_repr_and_token_is_read(self):
        s = Settings.from_env({"LLM_1_API_KEY": "sk-secret", "LLM_1_BASE_URL": "https://p", "LLM_1_MODEL": "m",
                               "TELEGRAM_BOT_TOKEN": "123:tok", "JOOBLE_API_KEY": "jk"})
        self.assertEqual(s.telegram_token, "123:tok")
        shown = repr(s)
        for secret in ("sk-secret", "123:tok", "jk"):
            self.assertNotIn(secret, shown)


class WhatsappSettingsTest(unittest.TestCase):
    BASE = {"LLM_1_API_KEY": "k", "LLM_1_BASE_URL": "https://p", "LLM_1_MODEL": "m"}

    def test_off_by_default_and_login_sits_next_to_the_database(self):
        s = Settings.from_env({**self.BASE, "LUICE_DB_PATH": "/data/luice.db"})
        self.assertFalse(s.whatsapp_enabled)
        self.assertEqual(s.whatsapp_auth_dir, "/data/whatsapp-auth")

    def test_pairing_number_is_kept_as_digits_and_hidden(self):
        s = Settings.from_env({**self.BASE, "WHATSAPP_PAIRING_NUMBER": "+234 807 800 2465"})
        self.assertEqual(s.whatsapp_pairing_number, "2348078002465")
        self.assertNotIn("2348078002465", repr(s))
        self.assertEqual(Settings.from_env(self.BASE).whatsapp_pairing_number, "")

    def test_switched_on_and_moved(self):
        s = Settings.from_env({**self.BASE, "WHATSAPP_ENABLED": "Yes", "WHATSAPP_AUTH_DIR": "/v/wa"})
        self.assertTrue(s.whatsapp_enabled)
        self.assertEqual(s.whatsapp_auth_dir, "/v/wa")


class LlmOrderTests(unittest.TestCase):
    def _env(self, order):
        env = {"LLM_1_API_KEY": "a", "LLM_1_NAME": "slow", "LLM_1_BASE_URL": "https://a/v1", "LLM_1_MODEL": "m",
               "LLM_2_API_KEY": "b", "LLM_2_NAME": "fast", "LLM_2_BASE_URL": "https://b/v1", "LLM_2_MODEL": "m",
               "LLM_3_API_KEY": "c", "LLM_3_NAME": "third", "LLM_3_BASE_URL": "https://c/v1", "LLM_3_MODEL": "m"}
        if order is not None:
            env["LLM_ORDER"] = order
        return [p.name for p in Settings.from_env(env).providers]

    def test_default_order_is_by_number(self):
        self.assertEqual(self._env(None), ["slow", "fast", "third"])

    def test_listed_providers_go_first_and_the_rest_follow(self):
        self.assertEqual(self._env("2,1"), ["fast", "slow", "third"])
        self.assertEqual(self._env("3"), ["third", "slow", "fast"])

    def test_junk_and_repeats_are_ignored(self):
        self.assertEqual(self._env("2, 2, x, 9, 0"), ["fast", "slow", "third"])
