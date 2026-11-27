import dataclasses
import tempfile
import unittest
from pathlib import Path

from edge_profile_picker.browsers import (
    KNOWN_BROWSERS,
    InstalledBrowser,
    browser_spec,
    browser_spec_for_desktop_file,
    browser_spec_or_default,
    detect_installed_browsers,
    detect_unsupported_browsers,
    find_executable,
    resolve_browser_executable,
    suggest_browser_index,
    user_data_dir_for,
)


SPECS_WITHOUT_FALLBACKS = [dataclasses.replace(spec, fallback_paths=()) for spec in KNOWN_BROWSERS]


def which_from(mapping: dict[str, str]):
    return mapping.get


class CatalogTests(unittest.TestCase):
    def test_browser_ids_are_unique(self):
        identifiers = [spec.browser_id for spec in KNOWN_BROWSERS]
        self.assertEqual(len(identifiers), len(set(identifiers)))

    def test_lookup_by_id_and_desktop_file(self):
        self.assertEqual(browser_spec("brave").name, "Brave")
        self.assertEqual(browser_spec_for_desktop_file("google-chrome.desktop").browser_id, "google-chrome")
        self.assertEqual(browser_spec_for_desktop_file("com.microsoft.Edge.desktop").browser_id, "microsoft-edge")
        self.assertIsNone(browser_spec_for_desktop_file("firefox.desktop"))

    def test_unknown_id_falls_back_to_edge(self):
        self.assertEqual(browser_spec_or_default("netscape").browser_id, "microsoft-edge")

    def test_user_data_dir_uses_xdg_config_home(self):
        self.assertEqual(user_data_dir_for(browser_spec("brave"), {"XDG_CONFIG_HOME": "/cfg"}),
                         Path("/cfg/BraveSoftware/Brave-Browser"))
        self.assertEqual(user_data_dir_for(browser_spec("microsoft-edge"), {"XDG_CONFIG_HOME": "/cfg"}),
                         Path("/cfg/microsoft-edge"))


class DetectInstalledBrowsersTests(unittest.TestCase):
    def test_detects_only_browsers_with_executables(self):
        which = which_from({"microsoft-edge-stable": "/usr/bin/microsoft-edge-stable", "brave": "/usr/bin/brave"})
        installed = detect_installed_browsers(which=which, environment={"XDG_CONFIG_HOME": "/cfg"}, specs=SPECS_WITHOUT_FALLBACKS)
        self.assertEqual([browser.spec.browser_id for browser in installed], ["microsoft-edge", "brave"])
        self.assertEqual(installed[1].user_data_dir, Path("/cfg/BraveSoftware/Brave-Browser"))

    def test_same_binary_is_listed_once(self):
        with tempfile.TemporaryDirectory() as directory:
            binary = Path(directory) / "chromium"
            binary.write_text("#!/bin/sh\n")
            alias = Path(directory) / "chromium-browser"
            alias.symlink_to(binary)
            which = which_from({"chromium": str(binary), "google-chrome-stable": str(alias)})
            installed = detect_installed_browsers(
                which=which, environment={"XDG_CONFIG_HOME": "/cfg"}, specs=SPECS_WITHOUT_FALLBACKS
            )
            self.assertEqual(len(installed), 1)

    def test_unsupported_browsers_are_reported(self):
        self.assertEqual(detect_unsupported_browsers(which_from({"firefox": "/usr/bin/firefox"})), ["firefox"])


class ResolveExecutableTests(unittest.TestCase):
    def test_prefers_configured_command(self):
        which = which_from({"my-edge": "/opt/bin/my-edge", "microsoft-edge-stable": "/usr/bin/microsoft-edge-stable"})
        self.assertEqual(resolve_browser_executable("my-edge", browser_spec("microsoft-edge"), which), "/opt/bin/my-edge")

    def test_ignores_missing_absolute_path_and_uses_spec(self):
        which = which_from({"vivaldi-stable": "/usr/bin/vivaldi-stable"})
        self.assertEqual(resolve_browser_executable("/nope/vivaldi", browser_spec("vivaldi"), which),
                         "/usr/bin/vivaldi-stable")

    def test_uses_executable_names_in_order(self):
        which = which_from({"chromium-browser": "/usr/bin/chromium-browser"})
        self.assertEqual(find_executable(browser_spec("chromium"), which), "/usr/bin/chromium-browser")

    def test_returns_none_when_not_found(self):
        self.assertIsNone(resolve_browser_executable(None, SPECS_WITHOUT_FALLBACKS[-1], lambda name: None))


class SuggestBrowserTests(unittest.TestCase):
    def setUp(self):
        self.temporary_directory = tempfile.TemporaryDirectory()
        root = Path(self.temporary_directory.name)
        self.edge = InstalledBrowser(browser_spec("microsoft-edge"), "/usr/bin/edge", root / "edge")
        self.brave = InstalledBrowser(browser_spec("brave"), "/usr/bin/brave", root / "brave")
        self.brave.user_data_dir.mkdir()
        (self.brave.user_data_dir / "Local State").write_text("{}")

    def tearDown(self):
        self.temporary_directory.cleanup()

    def test_prefers_current_default_browser(self):
        self.assertEqual(suggest_browser_index([self.edge, self.brave], ["microsoft-edge.desktop"]), 0)

    def test_skips_unknown_desktop_files_and_prefers_browser_with_profiles(self):
        self.assertEqual(suggest_browser_index([self.edge, self.brave], ["firefox.desktop", ""]), 1)

    def test_defaults_to_first(self):
        self.assertEqual(suggest_browser_index([self.edge], []), 0)


if __name__ == "__main__":
    unittest.main()
