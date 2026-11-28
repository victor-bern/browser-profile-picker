import sys
import unittest
from unittest import mock

from edge_profile_picker.config_manager import (
    CANCEL_DO_NOTHING,
    ROLE_PERSONAL,
    ROLE_WORK,
    Config,
    ProfileSlot,
)
from edge_profile_picker import main
from edge_profile_picker.main import choose_role, parse_arguments, resolve_role, shortcut_keys_for_labels
from edge_profile_picker.ui import PickerResult
from edge_profile_picker.url_handler import parse_target_url


def make_config(personal_directory: str, work_directory: str, on_cancel: str = CANCEL_DO_NOTHING) -> Config:
    return Config(
        browser="microsoft-edge",
        browser_executable="/usr/bin/edge",
        user_data_dir="/data",
        on_cancel=on_cancel,
        profiles={
            ROLE_PERSONAL: ProfileSlot("Pessoal", personal_directory),
            ROLE_WORK: ProfileSlot("Trabalho", work_directory),
        },
    )


class ChooseRoleTests(unittest.TestCase):
    def setUp(self):
        self.target = parse_target_url("https://example.com/")

    def test_returns_picked_role_without_configuring(self):
        configure_calls = []
        role, config = choose_role(
            self.target,
            make_config("Default", "Profile 1"),
            pick=lambda target, config: PickerResult(ROLE_WORK),
            configure=lambda config: configure_calls.append(config),
        )
        self.assertEqual(role, ROLE_WORK)
        self.assertEqual(configure_calls, [])

    def test_configure_reopens_picker_with_updated_config(self):
        swapped = make_config("Profile 1", "Default")
        results = iter([PickerResult(None, configure_requested=True), PickerResult(ROLE_PERSONAL)])
        seen_configs = []

        def pick(target, config):
            seen_configs.append(config)
            return next(results)

        role, config = choose_role(self.target, make_config("Default", "Profile 1"), pick, lambda config: swapped)
        self.assertEqual(role, ROLE_PERSONAL)
        self.assertIs(config, swapped)
        self.assertEqual(seen_configs[1].profiles[ROLE_PERSONAL].directory, "Profile 1")

    def test_cancelled_settings_keep_previous_config(self):
        original = make_config("Default", "Profile 1")
        results = iter([PickerResult(None, configure_requested=True), PickerResult(ROLE_WORK)])
        role, config = choose_role(self.target, original, lambda target, config: next(results), lambda config: None)
        self.assertIs(config, original)
        self.assertEqual(role, ROLE_WORK)

    def test_configure_request_does_not_trigger_cancel_action(self):
        results = iter([PickerResult(None, configure_requested=True), PickerResult(None)])
        role, _ = choose_role(
            self.target,
            make_config("Default", "Profile 1", on_cancel=ROLE_PERSONAL),
            lambda target, config: next(results),
            lambda config: None,
        )
        self.assertEqual(role, ROLE_PERSONAL)
        self.assertIsNone(next(results, None))


class LaunchWithoutUrlTests(unittest.TestCase):
    def run_without_url(self, argv: list[str]) -> tuple[int, mock.Mock, mock.Mock]:
        with mock.patch.object(main, "load_config", return_value=make_config("Default", "Profile 1")), \
                mock.patch.object(main, "resolve_browser_executable", return_value="/usr/bin/microsoft-edge-stable") as detect, \
                mock.patch.object(main, "launch_browser") as launch_browser, \
                mock.patch.object(main, "create_application") as create_application:
            exit_code = main.run(argv)
        self.assertFalse(create_application.called)
        return exit_code, detect, launch_browser

    def test_no_url_opens_edge_directly_without_any_window(self):
        exit_code, detect, launch_browser = self.run_without_url([])
        self.assertEqual(exit_code, main.EXIT_OK)
        launch_browser.assert_called_once_with("/usr/bin/microsoft-edge-stable")
        self.assertEqual(detect.call_args.args[0], "/usr/bin/edge")
        self.assertEqual(detect.call_args.args[1].browser_id, "microsoft-edge")

    def test_empty_url_from_desktop_entry_opens_edge(self):
        exit_code, _, launch_browser = self.run_without_url(["--"])
        self.assertEqual(exit_code, main.EXIT_OK)
        launch_browser.assert_called_once()


class SingleOpenProfileTests(unittest.TestCase):
    def config(self, enabled: bool = True) -> Config:
        config = make_config("Default", "Profile 1")
        config.open_in_only_open_profile = enabled
        return config

    def test_returns_the_only_open_configured_profile(self):
        self.assertEqual(main.single_open_role(self.config(), lambda path: {"Profile 1"}), ROLE_WORK)
        self.assertEqual(main.single_open_role(self.config(), lambda path: {"Default", "Profile 7"}), ROLE_PERSONAL)

    def test_asks_when_both_or_none_are_open(self):
        self.assertIsNone(main.single_open_role(self.config(), lambda path: {"Default", "Profile 1"}))
        self.assertIsNone(main.single_open_role(self.config(), lambda path: set()))
        self.assertIsNone(main.single_open_role(self.config(), lambda path: {"Profile 7"}))

    def test_disabled_option_never_skips_the_picker(self):
        def fail(path):
            raise AssertionError("open profiles must not be read when the option is off")

        self.assertIsNone(main.single_open_role(self.config(enabled=False), fail))

    def test_run_opens_link_directly_without_any_window(self):
        config = self.config()
        with mock.patch.object(main, "load_config", return_value=config), \
                mock.patch.object(main, "open_profile_directories", return_value={"Profile 1"}), \
                mock.patch.object(main, "resolve_browser_executable", return_value="/usr/bin/edge"), \
                mock.patch.object(main, "launch_in_profile") as launch_in_profile, \
                mock.patch.object(main, "create_application") as create_application, \
                mock.patch.object(main, "run_picker") as run_picker:
            exit_code = main.run(["--", "https://example.com/"])
        self.assertEqual(exit_code, main.EXIT_OK)
        self.assertFalse(create_application.called)
        self.assertFalse(run_picker.called)
        launch_in_profile.assert_called_once_with("/usr/bin/edge", config.user_data_path, "Profile 1", "https://example.com/")


class ResolveRoleTests(unittest.TestCase):
    def test_selected_role_wins(self):
        self.assertEqual(resolve_role(ROLE_WORK, ROLE_PERSONAL), ROLE_WORK)

    def test_cancel_with_nothing_returns_none(self):
        self.assertIsNone(resolve_role(None, CANCEL_DO_NOTHING))

    def test_cancel_uses_configured_role(self):
        self.assertEqual(resolve_role(None, ROLE_PERSONAL), ROLE_PERSONAL)


class ShortcutTests(unittest.TestCase):
    def test_uses_unique_initials(self):
        self.assertEqual(shortcut_keys_for_labels(["Pessoal", "Trabalho"]), [("P",), ("T",)])

    def test_skips_duplicate_or_non_letter_initials(self):
        self.assertEqual(shortcut_keys_for_labels(["Casa", "Cliente"]), [(), ()])
        self.assertEqual(shortcut_keys_for_labels(["1º", "Trabalho"]), [(), ("T",)])


class ArgumentTests(unittest.TestCase):
    def test_url_after_separator_is_not_treated_as_option(self):
        self.assertEqual(parse_arguments(["--", "--user-data-dir=/tmp"]).url, "--user-data-dir=/tmp")

    def test_settings_flag(self):
        arguments = parse_arguments(["--settings"])
        self.assertTrue(arguments.settings)
        self.assertIsNone(arguments.url)

    def test_core_modules_do_not_import_qt(self):
        self.assertNotIn("PyQt6.QtWidgets", sys.modules)


if __name__ == "__main__":
    unittest.main()
