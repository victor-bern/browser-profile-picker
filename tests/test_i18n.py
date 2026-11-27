import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

from edge_profile_picker import i18n
from edge_profile_picker.config_manager import (
    ROLE_PERSONAL,
    ROLE_WORK,
    Config,
    ProfileSlot,
    build_initial_config,
    load_config,
    parse_config,
    save_config,
)
from edge_profile_picker.installer import render_desktop_entry
from edge_profile_picker.main import apply_language, shortcut_keys_for_labels
from edge_profile_picker.url_handler import InvalidUrlError, parse_target_url
from tests.language import use_language

PROJECT_ROOT = Path(__file__).resolve().parent.parent


class CatalogTests(unittest.TestCase):
    def test_every_language_has_the_same_keys_as_english(self):
        english_keys = set(i18n.catalog("en"))
        for language in i18n.SUPPORTED_LANGUAGES:
            with self.subTest(language=language):
                self.assertEqual(set(i18n.catalog(language)), english_keys)

    def test_placeholders_match_english(self):
        english = i18n.catalog("en")
        for language in i18n.SUPPORTED_LANGUAGES:
            for key, template in i18n.catalog(language).items():
                with self.subTest(language=language, key=key):
                    self.assertEqual(i18n.placeholders(template), i18n.placeholders(english[key]))

    def test_no_empty_messages(self):
        for language in i18n.SUPPORTED_LANGUAGES:
            for key, template in i18n.catalog(language).items():
                with self.subTest(language=language, key=key):
                    self.assertTrue(template.strip())

    def test_every_language_has_a_native_name_and_desktop_locale(self):
        for language in i18n.SUPPORTED_LANGUAGES:
            self.assertIn(language, i18n.LANGUAGE_NAMES)
            if language != i18n.FALLBACK_LANGUAGE:
                self.assertIn(language, i18n.DESKTOP_LOCALE_CODES)


class DetectLanguageTests(unittest.TestCase):
    def test_reads_lang(self):
        cases = {
            "pt_BR.UTF-8": "pt",
            "pt_PT.UTF-8": "pt",
            "es_MX.UTF-8": "es",
            "ja_JP.UTF-8": "ja",
            "zh_CN.UTF-8": "zh",
            "zh_TW.UTF-8": "zh",
            "ko_KR.UTF-8": "ko",
            "ru_RU.UTF-8": "ru",
            "en_US.UTF-8": "en",
            "sr_RS@latin": "en",
        }
        for value, expected in cases.items():
            with self.subTest(value=value):
                self.assertEqual(i18n.detect_language({"LANG": value}), expected)

    def test_unsupported_or_missing_language_falls_back_to_english(self):
        for environment in ({}, {"LANG": "C"}, {"LANG": "POSIX"}, {"LANG": "fr_FR.UTF-8"}, {"LANG": "de_DE.UTF-8"}):
            with self.subTest(environment=environment):
                self.assertEqual(i18n.detect_language(environment), "en")

    def test_priority_follows_gettext_order(self):
        environment = {"LANGUAGE": "fr:ja", "LC_ALL": "ru_RU.UTF-8", "LC_MESSAGES": "ko_KR.UTF-8", "LANG": "es_ES.UTF-8"}
        self.assertEqual(i18n.detect_language(environment), "ja")
        del environment["LANGUAGE"]
        self.assertEqual(i18n.detect_language(environment), "ru")
        del environment["LC_ALL"]
        self.assertEqual(i18n.detect_language(environment), "ko")
        del environment["LC_MESSAGES"]
        self.assertEqual(i18n.detect_language(environment), "es")

    def test_configured_language_overrides_system(self):
        self.assertEqual(i18n.resolve_language("ko", {"LANG": "pt_BR.UTF-8"}), "ko")
        self.assertEqual(i18n.resolve_language("auto", {"LANG": "pt_BR.UTF-8"}), "pt")
        self.assertEqual(i18n.resolve_language("klingon", {"LANG": "ru_RU.UTF-8"}), "ru")
        self.assertEqual(i18n.resolve_language(None, {}), "en")


class TranslateTests(unittest.TestCase):
    def test_translates_and_formats(self):
        self.assertEqual(i18n.translate("picker.window_title", "en", browser="Brave"), "Open link in Brave")
        self.assertEqual(i18n.translate("picker.window_title", "pt", browser="Brave"), "Abrir link no Brave")
        self.assertEqual(i18n.translate("picker.window_title", "ja", browser="Brave"), "Brave でリンクを開く")

    def test_uses_current_language(self):
        use_language(self, "es")
        self.assertEqual(i18n.translate("picker.cancel"), "Cancelar")
        use_language(self, "ko")
        self.assertEqual(i18n.translate("picker.cancel"), "취소")

    def test_unknown_language_falls_back_to_english(self):
        use_language(self, "xx")
        self.assertEqual(i18n.current_language(), "en")

    def test_errors_follow_current_language(self):
        use_language(self, "ru")
        with self.assertRaises(InvalidUrlError) as raised:
            parse_target_url("ftp://example.com")
        self.assertEqual(str(raised.exception), "Принимаются только адреса http:// и https://.")

    def test_yes_answers_per_language(self):
        accepted = {"en": "yes", "pt": "sim", "es": "sí", "ja": "はい", "zh": "是", "ko": "네", "ru": "да"}
        for language, answer in accepted.items():
            with self.subTest(language=language):
                self.assertTrue(i18n.is_yes(answer, language))
                self.assertTrue(i18n.is_yes("Y", language))
                self.assertFalse(i18n.is_yes("", language))
                self.assertFalse(i18n.is_yes("n", language))


class LanguageSettingTests(unittest.TestCase):
    def base_data(self) -> dict:
        return {
            "profiles": {
                "personal": {"label": "A", "directory": "Default"},
                "work": {"label": "B", "directory": "Profile 1"},
            }
        }

    def test_language_defaults_to_auto(self):
        self.assertEqual(parse_config(self.base_data()).language, "auto")

    def test_invalid_language_becomes_auto(self):
        self.assertEqual(parse_config(self.base_data() | {"language": "xx"}).language, "auto")

    def test_language_round_trip(self):
        config = Config(language="zh", profiles={ROLE_PERSONAL: ProfileSlot("A", "Default"),
                                                 ROLE_WORK: ProfileSlot("B", "Profile 1")})
        with tempfile.TemporaryDirectory() as directory:
            path = Path(directory) / "config.toml"
            save_config(config, path)
            self.assertEqual(load_config(path).language, "zh")

    def test_apply_language_uses_configured_language(self):
        use_language(self, "en")
        apply_language(Config(language="ja"))
        self.assertEqual(i18n.current_language(), "ja")

    def test_default_profile_labels_follow_language(self):
        expected = {"en": ("Personal", "Work"), "pt": ("Pessoal", "Trabalho"), "ja": ("個人", "仕事"), "ru": ("Личный", "Рабочий")}
        for language, (personal, work) in expected.items():
            with self.subTest(language=language):
                use_language(self, language)
                config = build_initial_config([], "microsoft-edge", "", Path("/d"))
                self.assertEqual((config.profiles[ROLE_PERSONAL].label, config.profiles[ROLE_WORK].label), ("", ""))
                self.assertEqual((config.display_label(ROLE_PERSONAL), config.display_label(ROLE_WORK)), (personal, work))


class ShortcutTests(unittest.TestCase):
    def test_letter_shortcuts_per_language(self):
        self.assertEqual(shortcut_keys_for_labels(["Personal", "Work"]), [("P",), ("W",)])
        self.assertEqual(shortcut_keys_for_labels(["Личный", "Рабочий"]), [("Л",), ("Р",)])
        self.assertEqual(shortcut_keys_for_labels(["個人", "仕事"]), [(), ()])
        self.assertEqual(shortcut_keys_for_labels(["个人", "工作"]), [(), ()])
        self.assertEqual(shortcut_keys_for_labels(["개인", "업무"]), [(), ()])
        self.assertEqual(shortcut_keys_for_labels(["Personal", "Trabajo"]), [("P",), ("T",)])


class DesktopEntryTests(unittest.TestCase):
    def test_desktop_entry_has_every_translation(self):
        entry = render_desktop_entry(Path("/home/user/.local/bin/edge-profile-picker"))
        self.assertIn("Name=Browser Profile Picker\n", entry)
        self.assertIn("Name[pt_BR]=Seletor de Perfil do Navegador\n", entry)
        self.assertIn("Name[ja]=ブラウザープロファイル選択\n", entry)
        self.assertIn("Name[zh_CN]=浏览器配置文件选择器\n", entry)
        self.assertIn("Name[ko]=브라우저 프로필 선택기\n", entry)
        self.assertIn("Name[ru]=Выбор профиля браузера\n", entry)
        self.assertIn("Name[es]=Selector de perfil del navegador\n", entry)
        self.assertIn("Name[ru]=Настроить профили\n", entry)

    def test_desktop_entry_is_independent_of_current_language(self):
        use_language(self, "ko")
        self.assertIn("Name=Browser Profile Picker\n", render_desktop_entry(Path("/x")))


class CommandLineTests(unittest.TestCase):
    def run_cli(self, *arguments: str, lang: str) -> subprocess.CompletedProcess:
        with tempfile.TemporaryDirectory() as directory:
            environment = {"LANG": lang, "XDG_CONFIG_HOME": directory, "PATH": "/usr/bin:/bin"}
            return subprocess.run([sys.executable, "-m", "edge_profile_picker.i18n", *arguments], cwd=PROJECT_ROOT,
                                  env=environment, capture_output=True, text=True, check=False)

    def test_prints_translated_message(self):
        result = self.run_cli("shell.pyqt_missing", "command=sudo pacman -S python-pyqt6", lang="es_ES.UTF-8")
        self.assertEqual(result.stdout.strip(), "PyQt6 no está instalado. ¿Ejecutar «sudo pacman -S python-pyqt6»?")

    def test_is_yes_exit_code(self):
        self.assertEqual(self.run_cli("--is-yes", "да", lang="ru_RU.UTF-8").returncode, 0)
        self.assertEqual(self.run_cli("--is-yes", "no", lang="ru_RU.UTF-8").returncode, 1)

    def test_falls_back_to_english(self):
        self.assertEqual(self.run_cli("picker.cancel", lang="fr_FR.UTF-8").stdout.strip(), "Cancel")


if __name__ == "__main__":
    unittest.main()
