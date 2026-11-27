import json
import os
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path
from unittest import mock

from edge_profile_picker import installer
from tests.language import use_language
from edge_profile_picker.browsers import InstalledBrowser, browser_spec
from edge_profile_picker.config_manager import ROLE_PERSONAL, ROLE_WORK, load_config, save_config
from edge_profile_picker.installer import (
    DESKTOP_FILE_NAME,
    KDE_BROWSER_KEY,
    CommandResult,
    InstallPaths,
    install,
    merge_backup,
    quote_desktop_exec_argument,
    render_desktop_entry,
    uninstall,
)

PACKAGE_DIR = Path(installer.__file__).resolve().parent


class FakeDesktop:
    def __init__(self, http="microsoft-edge.desktop", https="microsoft-edge.desktop", kde_browser=""):
        self.handlers = {"x-scheme-handler/http": http, "x-scheme-handler/https": https}
        self.kde_browser = kde_browser
        self.calls: list[list[str]] = []

    def __call__(self, arguments: list[str]) -> CommandResult:
        self.calls.append(arguments)
        if arguments[:3] == ["xdg-mime", "query", "default"]:
            return CommandResult(0, self.handlers.get(arguments[3], "") + "\n")
        if arguments[:2] == ["xdg-mime", "default"]:
            for mime_type in arguments[3:]:
                self.handlers[mime_type] = arguments[2]
            return CommandResult(0, "")
        if arguments[0] == "kreadconfig6":
            return CommandResult(0, self.kde_browser + "\n")
        if arguments[0] == "kwriteconfig6":
            self.kde_browser = "" if arguments[-1] == "--delete" else arguments[-1]
            return CommandResult(0, "")
        return CommandResult(0, "")


class InstallerTestCase(unittest.TestCase):
    def setUp(self):
        use_language(self, "pt")
        self.temporary_directory = tempfile.TemporaryDirectory()
        home = Path(self.temporary_directory.name)
        self.paths = InstallPaths.from_environment({"HOME": str(home)})
        self.edge = self.add_browser("microsoft-edge", "/usr/bin/microsoft-edge-stable",
                                     {"Default": "Perfil 1", "Profile 1": "Perfil 2"})
        self.installed_browsers = [self.edge]
        self.unsupported_browsers: list[str] = []
        for name, value in (("detect_installed_browsers", lambda **kwargs: list(self.installed_browsers)),
                            ("detect_unsupported_browsers", lambda: list(self.unsupported_browsers))):
            patcher = mock.patch.object(installer, name, side_effect=value)
            patcher.start()
            self.addCleanup(patcher.stop)
        self.messages: list[str] = []

    def add_browser(self, browser_id: str, executable: str, profile_names: dict[str, str]) -> InstalledBrowser:
        spec = browser_spec(browser_id)
        user_data_dir = self.paths.config_home / spec.config_dir_name
        user_data_dir.mkdir(parents=True)
        for directory in profile_names:
            (user_data_dir / directory).mkdir()
        if profile_names:
            info_cache = {directory: {"name": name} for directory, name in profile_names.items()}
            (user_data_dir / "Local State").write_text(json.dumps({"profile": {"info_cache": info_cache}}), encoding="utf-8")
        return InstalledBrowser(spec, executable, user_data_dir)

    def tearDown(self):
        self.temporary_directory.cleanup()

    def install_answering(
        self, answers: list[str], reconfigure: bool = False, desktop: FakeDesktop | None = None
    ) -> list[tuple[str, str]]:
        questions: list[tuple[str, str]] = []
        remaining = iter(answers)

        def ask(question: str, default: str) -> str:
            questions.append((question, default))
            return next(remaining)

        install(self.paths, PACKAGE_DIR, runner=desktop or FakeDesktop(), output=self.messages.append,
                python_executable=sys.executable, ask=ask, reconfigure=reconfigure)
        return questions

    def mapping(self) -> tuple[str, str]:
        config = load_config(self.paths.config_file)
        return config.profiles[ROLE_PERSONAL].directory, config.profiles[ROLE_WORK].directory

    def rename_profile(self, role: str, label: str) -> None:
        config = load_config(self.paths.config_file)
        config.profiles[role].label = label
        save_config(config, self.paths.config_file)

    def run_install(self, desktop: FakeDesktop, confirm=lambda question: True) -> int:
        return install(self.paths, PACKAGE_DIR, runner=desktop, confirm=confirm, output=self.messages.append,
                       python_executable=sys.executable)


class InstallTests(InstallerTestCase):
    def test_install_registers_handler_and_writes_files(self):
        desktop = FakeDesktop()
        self.assertEqual(self.run_install(desktop), 0)

        self.assertTrue((self.paths.app_dir / "edge_profile_picker" / "main.py").is_file())
        self.assertFalse(list(self.paths.app_dir.rglob("__pycache__")))
        self.assertTrue(os.access(self.paths.launcher, os.X_OK))
        self.assertIn("MimeType=x-scheme-handler/http;x-scheme-handler/https;", self.paths.desktop_file.read_text())
        self.assertEqual(desktop.handlers["x-scheme-handler/https"], DESKTOP_FILE_NAME)
        self.assertEqual(desktop.kde_browser, DESKTOP_FILE_NAME)

        backup = json.loads(self.paths.backup_file.read_text())
        self.assertEqual(backup["x-scheme-handler/http"], "microsoft-edge.desktop")
        self.assertEqual(backup[KDE_BROWSER_KEY], "")

        config = load_config(self.paths.config_file)
        self.assertEqual(config.profiles[ROLE_PERSONAL].directory, "Default")
        self.assertEqual(config.profiles[ROLE_WORK].directory, "Profile 1")

    def test_declined_confirmation_changes_nothing(self):
        desktop = FakeDesktop()
        self.assertEqual(self.run_install(desktop, confirm=lambda question: False), 1)
        self.assertEqual(desktop.handlers["x-scheme-handler/https"], "microsoft-edge.desktop")
        self.assertFalse(self.paths.desktop_file.exists())
        self.assertFalse(self.paths.backup_file.exists())
        self.assertFalse(any(call[:2] == ["xdg-mime", "default"] for call in desktop.calls))

    def test_reinstall_keeps_original_backup_and_config(self):
        desktop = FakeDesktop(http="firefox.desktop", https="firefox.desktop")
        self.run_install(desktop)
        self.rename_profile(ROLE_PERSONAL, "Casa")
        self.run_install(desktop)

        backup = json.loads(self.paths.backup_file.read_text())
        self.assertEqual(backup["x-scheme-handler/https"], "firefox.desktop")
        self.assertEqual(load_config(self.paths.config_file).profiles[ROLE_PERSONAL].label, "Casa")

    def test_launcher_script_runs_package(self):
        self.run_install(FakeDesktop())
        result = subprocess.run([str(self.paths.launcher), "--version"], capture_output=True, text=True, check=False)
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertIn("edge-profile-picker", result.stdout)


class ProfileRoleQuestionTests(InstallerTestCase):
    def test_user_chooses_which_profile_is_personal_and_work(self):
        questions = self.install_answering(["2", "1"])
        self.assertEqual(self.mapping(), ("Profile 1", "Default"))
        self.assertEqual(questions, [("Qual destes é o perfil Pessoal?", "1"), ("Qual destes é o perfil Trabalho?", "1")])
        self.assertTrue(any("Perfil 2 (Profile 1)" in message for message in self.messages))

    def test_empty_answer_accepts_suggestion(self):
        self.install_answering(["", ""])
        self.assertEqual(self.mapping(), ("Default", "Profile 1"))

    def test_work_suggestion_skips_profile_already_chosen_as_personal(self):
        questions = self.install_answering(["2", ""])
        self.assertEqual(questions[1], ("Qual destes é o perfil Trabalho?", "1"))
        self.assertEqual(self.mapping(), ("Profile 1", "Default"))

    def test_rejects_invalid_and_duplicated_answers(self):
        self.install_answering(["9", "abc", "1", "1", "2"])
        self.assertEqual(self.mapping(), ("Default", "Profile 1"))
        self.assertTrue(any("1 a 2" in message for message in self.messages))
        self.assertTrue(any("já foi escolhido" in message for message in self.messages))

    def test_existing_config_is_not_asked_again_without_reconfigure(self):
        self.install_answering(["2", "1"])
        questions = self.install_answering([])
        self.assertEqual(questions, [])
        self.assertEqual(self.mapping(), ("Profile 1", "Default"))

    def test_reconfigure_changes_profiles_and_keeps_labels(self):
        self.install_answering(["2", "1"])
        self.rename_profile(ROLE_PERSONAL, "Casa")
        questions = self.install_answering(["1", "2"], reconfigure=True)
        self.assertEqual(questions[0], ("Qual destes é o perfil Casa?", "2"))
        self.assertEqual(self.mapping(), ("Default", "Profile 1"))
        self.assertEqual(load_config(self.paths.config_file).profiles[ROLE_PERSONAL].label, "Casa")


class BrowserChoiceTests(InstallerTestCase):
    def setUp(self):
        super().setUp()
        self.brave = self.add_browser("brave", "/usr/bin/brave", {"Default": "Casa", "Profile 3": "Firma"})
        self.installed_browsers = [self.edge, self.brave]

    def test_single_browser_is_used_without_asking(self):
        self.installed_browsers = [self.edge]
        questions = self.install_answering(["", ""])
        self.assertNotIn("Qual navegador usar?", [question for question, _ in questions])
        self.assertEqual(load_config(self.paths.config_file).browser, "microsoft-edge")

    def test_asks_which_browser_and_suggests_current_default(self):
        desktop = FakeDesktop(http="brave-browser.desktop", https="brave-browser.desktop")
        questions = self.install_answering(["", "", ""], desktop=desktop)
        self.assertEqual(questions[0], ("Qual navegador usar?", "2"))
        config = load_config(self.paths.config_file)
        self.assertEqual(config.browser, "brave")
        self.assertEqual(config.browser_executable, "/usr/bin/brave")
        self.assertEqual(config.user_data_path, self.brave.user_data_dir)
        self.assertEqual(self.mapping(), ("Default", "Profile 3"))
        self.assertIn("Icon=brave-browser", self.paths.desktop_file.read_text())

    def test_user_can_pick_another_browser(self):
        desktop = FakeDesktop(http="brave-browser.desktop", https="brave-browser.desktop")
        self.install_answering(["1", "2", "1"], desktop=desktop)
        config = load_config(self.paths.config_file)
        self.assertEqual(config.browser, "microsoft-edge")
        self.assertEqual(self.mapping(), ("Profile 1", "Default"))
        self.assertIn("Icon=microsoft-edge", self.paths.desktop_file.read_text())

    def test_without_questions_uses_suggestion(self):
        desktop = FakeDesktop(http="brave-browser.desktop", https="brave-browser.desktop")
        install(self.paths, PACKAGE_DIR, runner=desktop, output=self.messages.append, python_executable=sys.executable)
        self.assertEqual(load_config(self.paths.config_file).browser, "brave")

    def test_reconfigure_switches_browser_and_keeps_labels(self):
        self.install_answering(["1", "", ""])
        self.rename_profile(ROLE_WORK, "Firma")
        questions = self.install_answering(["2", "2", "1"], reconfigure=True)
        self.assertEqual(questions[0], ("Qual navegador usar?", "1"))
        self.assertEqual(questions[1], ("Qual destes é o perfil Pessoal?", "1"))
        self.assertEqual(questions[2], ("Qual destes é o perfil Firma?", "1"))
        config = load_config(self.paths.config_file)
        self.assertEqual(config.browser, "brave")
        self.assertEqual(config.profiles[ROLE_WORK].label, "Firma")
        self.assertEqual(self.mapping(), ("Profile 3", "Default"))

    def test_warns_when_browser_has_no_profiles_yet(self):
        self.installed_browsers = [self.add_browser("vivaldi", "/usr/bin/vivaldi-stable", {})]
        self.install_answering([])
        self.assertTrue(any("--reconfigure" in message for message in self.messages))
        self.assertEqual(load_config(self.paths.config_file).browser, "vivaldi")


class NoSupportedBrowserTests(InstallerTestCase):
    def test_aborts_without_changing_anything(self):
        self.installed_browsers = []
        self.unsupported_browsers = ["firefox"]
        desktop = FakeDesktop()
        self.assertEqual(self.run_install(desktop), 1)
        self.assertFalse(self.paths.desktop_file.exists())
        self.assertFalse(self.paths.config_file.exists())
        self.assertFalse(any(call[:2] == ["xdg-mime", "default"] for call in desktop.calls))
        self.assertTrue(any("firefox" in message for message in self.messages))

    def test_existing_config_allows_reinstall(self):
        self.run_install(FakeDesktop())
        self.installed_browsers = []
        self.assertEqual(self.run_install(FakeDesktop()), 0)


class UninstallTests(InstallerTestCase):
    def test_uninstall_restores_previous_handlers(self):
        desktop = FakeDesktop(http="firefox.desktop", https="firefox.desktop", kde_browser="firefox.desktop")
        self.run_install(desktop)
        self.assertEqual(uninstall(self.paths, runner=desktop, output=self.messages.append), 0)

        self.assertEqual(desktop.handlers["x-scheme-handler/http"], "firefox.desktop")
        self.assertEqual(desktop.handlers["x-scheme-handler/https"], "firefox.desktop")
        self.assertEqual(desktop.kde_browser, "firefox.desktop")
        for path in (self.paths.desktop_file, self.paths.launcher, self.paths.app_dir, self.paths.state_dir):
            self.assertFalse(path.exists(), path)
        self.assertTrue(self.paths.config_file.exists())

    def test_uninstall_deletes_kde_browser_key_when_it_was_empty(self):
        desktop = FakeDesktop()
        self.run_install(desktop)
        uninstall(self.paths, runner=desktop, output=self.messages.append)
        self.assertEqual(desktop.kde_browser, "")
        self.assertIn(["kwriteconfig6", "--file", "kdeglobals", "--group", "General", "--key", "BrowserApplication", "--delete"],
                      desktop.calls)

    def test_uninstall_does_not_touch_handlers_changed_by_user(self):
        desktop = FakeDesktop()
        self.run_install(desktop)
        desktop.handlers["x-scheme-handler/https"] = "chromium.desktop"
        uninstall(self.paths, runner=desktop, output=self.messages.append)
        self.assertEqual(desktop.handlers["x-scheme-handler/https"], "chromium.desktop")
        self.assertEqual(desktop.handlers["x-scheme-handler/http"], "microsoft-edge.desktop")

    def test_purge_removes_config(self):
        desktop = FakeDesktop()
        self.run_install(desktop)
        uninstall(self.paths, runner=desktop, output=self.messages.append, purge=True)
        self.assertFalse(self.paths.config_dir.exists())

    def test_without_backup_restores_configured_browser(self):
        brave = self.add_browser("brave", "/usr/bin/brave", {"Default": "A", "Profile 1": "B"})
        self.installed_browsers = [brave]
        desktop = FakeDesktop(http="brave-browser.desktop", https="brave-browser.desktop")
        self.run_install(desktop)
        self.paths.backup_file.unlink()
        self.paths.applications_dir.joinpath("brave-browser.desktop").write_text("[Desktop Entry]\n")
        uninstall(self.paths, runner=desktop, output=self.messages.append)
        self.assertEqual(desktop.handlers["x-scheme-handler/https"], "brave-browser.desktop")

    def test_declined_uninstall_changes_nothing(self):
        desktop = FakeDesktop()
        self.run_install(desktop)
        self.assertEqual(uninstall(self.paths, runner=desktop, confirm=lambda question: False, output=self.messages.append), 1)
        self.assertEqual(desktop.handlers["x-scheme-handler/https"], DESKTOP_FILE_NAME)
        self.assertTrue(self.paths.desktop_file.exists())


class HelperTests(unittest.TestCase):
    def test_merge_backup_never_records_own_desktop_file(self):
        merged = merge_backup({"x-scheme-handler/http": "firefox.desktop"}, {"x-scheme-handler/http": DESKTOP_FILE_NAME})
        self.assertEqual(merged["x-scheme-handler/http"], "firefox.desktop")

    def test_quote_desktop_exec_argument(self):
        self.assertEqual(quote_desktop_exec_argument("/home/user/.local/bin/app"), "/home/user/.local/bin/app")
        self.assertEqual(quote_desktop_exec_argument("/home/my user/app"), '"/home/my user/app"')
        self.assertEqual(quote_desktop_exec_argument("/home/100%/app"), "/home/100%%/app")

    def test_desktop_entry_passes_url_after_separator(self):
        entry = render_desktop_entry(Path("/home/user/.local/bin/edge-profile-picker"))
        self.assertIn("Exec=/home/user/.local/bin/edge-profile-picker -- %u\n", entry)
        self.assertIn("Exec=/home/user/.local/bin/edge-profile-picker --settings\n", entry)


if __name__ == "__main__":
    unittest.main()
