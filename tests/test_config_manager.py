import tempfile
import tomllib
import unittest
from pathlib import Path

from edge_profile_picker.config_manager import (
    CANCEL_DO_NOTHING,
    ROLE_PERSONAL,
    ROLE_WORK,
    Config,
    ConfigError,
    ProfileSlot,
    build_initial_config,
    config_path,
    load_config,
    parse_config,
    save_config,
    serialize_config,
)
from edge_profile_picker.profile_manager import BrowserProfile
from tests.language import use_language


def sample_config() -> Config:
    return Config(
        browser="brave",
        browser_executable="/usr/bin/brave",
        user_data_dir="~/.config/microsoft-edge",
        on_cancel=ROLE_WORK,
        remember_domains=False,
        profiles={
            ROLE_PERSONAL: ProfileSlot("Casa", "Default"),
            ROLE_WORK: ProfileSlot('Trabalho "Empresa" \\ ç', "Profile 1"),
        },
    )


class ConfigRoundTripTests(unittest.TestCase):
    def setUp(self):
        self.temporary_directory = tempfile.TemporaryDirectory()
        self.path = Path(self.temporary_directory.name) / "nested" / "config.toml"

    def tearDown(self):
        self.temporary_directory.cleanup()

    def test_save_and_load_round_trip(self):
        config = sample_config()
        save_config(config, self.path)
        self.assertEqual(load_config(self.path), config)

    def test_serialized_output_is_valid_toml(self):
        data = tomllib.loads(serialize_config(sample_config()))
        self.assertEqual(data["profiles"]["work"]["label"], 'Trabalho "Empresa" \\ ç')
        self.assertIs(data["remember_domains"], False)

    def test_missing_file_returns_none(self):
        self.assertIsNone(load_config(self.path))

    def test_invalid_toml_raises(self):
        self.path.parent.mkdir(parents=True)
        self.path.write_text("this is = = not toml", encoding="utf-8")
        with self.assertRaises(ConfigError):
            load_config(self.path)

    def test_save_leaves_no_temporary_files(self):
        save_config(sample_config(), self.path)
        self.assertEqual([entry.name for entry in self.path.parent.iterdir()], ["config.toml"])

    def test_user_data_path_expands_home(self):
        self.assertFalse(str(sample_config().user_data_path).startswith("~"))


class ParseConfigTests(unittest.TestCase):
    def setUp(self):
        use_language(self, "pt")

    def base_data(self) -> dict:
        return {
            "profiles": {
                "personal": {"label": "Pessoal", "directory": "Default"},
                "work": {"label": "Trabalho", "directory": "Profile 1"},
            }
        }

    def test_defaults_for_optional_fields(self):
        config = parse_config(self.base_data())
        self.assertEqual(config.on_cancel, CANCEL_DO_NOTHING)
        self.assertFalse(config.remember_domains)
        self.assertEqual(config.browser_executable, "")
        self.assertEqual(config.browser, "microsoft-edge")

    def test_only_open_profile_option_defaults_to_off(self):
        self.assertFalse(parse_config(self.base_data()).open_in_only_open_profile)
        self.assertFalse(parse_config(self.base_data() | {"open_in_only_open_profile": "yes"}).open_in_only_open_profile)
        self.assertTrue(parse_config(self.base_data() | {"open_in_only_open_profile": True}).open_in_only_open_profile)

    def test_reads_legacy_edge_executable_key(self):
        data = self.base_data() | {"edge_executable": "/usr/bin/microsoft-edge-stable"}
        config = parse_config(data)
        self.assertEqual(config.browser, "microsoft-edge")
        self.assertEqual(config.browser_executable, "/usr/bin/microsoft-edge-stable")

    def test_unknown_browser_falls_back_to_edge(self):
        self.assertEqual(parse_config(self.base_data() | {"browser": "netscape"}).browser, "microsoft-edge")

    def test_browser_spec_matches_browser_id(self):
        self.assertEqual(parse_config(self.base_data() | {"browser": "vivaldi"}).browser_spec.name, "Vivaldi")

    def test_invalid_on_cancel_falls_back_to_nothing(self):
        data = self.base_data() | {"on_cancel": "explode"}
        self.assertEqual(parse_config(data).on_cancel, CANCEL_DO_NOTHING)

    def test_empty_label_uses_default(self):
        data = self.base_data()
        data["profiles"]["work"]["label"] = "   "
        config = parse_config(data)
        self.assertEqual(config.profiles[ROLE_WORK].label, "")
        self.assertEqual(config.display_label(ROLE_WORK), "Trabalho")

    def test_default_label_in_any_language_is_stored_as_automatic(self):
        for label in ("Pessoal", "Personal", "個人", "Личный"):
            with self.subTest(label=label):
                data = self.base_data()
                data["profiles"]["personal"]["label"] = label
                self.assertEqual(parse_config(data).profiles[ROLE_PERSONAL].label, "")

    def test_custom_label_is_kept(self):
        data = self.base_data()
        data["profiles"]["work"]["label"] = "  Firma  "
        config = parse_config(data)
        self.assertEqual(config.profiles[ROLE_WORK].label, "Firma")
        self.assertEqual(config.display_label(ROLE_WORK), "Firma")

    def test_missing_profile_section_raises(self):
        data = self.base_data()
        del data["profiles"]["work"]
        with self.assertRaises(ConfigError):
            parse_config(data)

    def test_missing_directory_raises(self):
        data = self.base_data()
        del data["profiles"]["personal"]["directory"]
        with self.assertRaises(ConfigError):
            parse_config(data)

    def test_missing_profiles_raises(self):
        with self.assertRaises(ConfigError):
            parse_config({})


class InitialConfigTests(unittest.TestCase):
    def test_maps_first_profile_to_personal_and_second_to_work(self):
        profiles = [BrowserProfile("Default", "Perfil 1", ""), BrowserProfile("Profile 1", "Perfil 2", "")]
        config = build_initial_config(profiles, "microsoft-edge", "/usr/bin/edge", Path("/data"))
        self.assertEqual(config.profiles[ROLE_PERSONAL].directory, "Default")
        self.assertEqual(config.profiles[ROLE_WORK].directory, "Profile 1")
        self.assertEqual(config.user_data_dir, "/data")

    def test_personal_email_provider_goes_to_personal_even_when_not_first(self):
        profiles = [
            BrowserProfile("Default", "Perfil 1", "alguem@empresa.tech"),
            BrowserProfile("Profile 1", "Perfil 2", "alguem@hotmail.com"),
        ]
        config = build_initial_config(profiles, "microsoft-edge", "/usr/bin/edge", Path("/data"))
        self.assertEqual(config.profiles[ROLE_PERSONAL].directory, "Profile 1")
        self.assertEqual(config.profiles[ROLE_WORK].directory, "Default")

    def test_regional_personal_domains_are_recognized(self):
        profiles = [
            BrowserProfile("Default", "A", "alguem@empresa.com.br"),
            BrowserProfile("Profile 1", "B", "alguem@outlook.com.br"),
        ]
        self.assertEqual(build_initial_config(profiles, "microsoft-edge", "", Path("/d")).profiles[ROLE_PERSONAL].directory, "Profile 1")

    def test_keeps_directory_order_when_emails_are_not_conclusive(self):
        profiles = [
            BrowserProfile("Default", "A", "a@gmail.com"),
            BrowserProfile("Profile 1", "B", "b@hotmail.com"),
        ]
        config = build_initial_config(profiles, "microsoft-edge", "", Path("/d"))
        self.assertEqual(config.profiles[ROLE_PERSONAL].directory, "Default")
        self.assertEqual(config.profiles[ROLE_WORK].directory, "Profile 1")

    def test_config_path_uses_xdg_config_home(self):
        self.assertEqual(config_path({"XDG_CONFIG_HOME": "/cfg"}), Path("/cfg/edge-profile-picker/config.toml"))


if __name__ == "__main__":
    unittest.main()
