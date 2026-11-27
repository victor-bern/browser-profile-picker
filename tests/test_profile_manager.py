import json
import tempfile
import unittest
from pathlib import Path

from edge_profile_picker.profile_manager import (
    BrowserProfile,
    ProfileReadError,
    profile_directory_exists,
    read_profiles,
)


def write_local_state(user_data_dir: Path, info_cache: object) -> None:
    (user_data_dir / "Local State").write_text(json.dumps({"profile": {"info_cache": info_cache}}), encoding="utf-8")


class ReadProfilesTests(unittest.TestCase):
    def setUp(self):
        self.temporary_directory = tempfile.TemporaryDirectory()
        self.user_data_dir = Path(self.temporary_directory.name)

    def tearDown(self):
        self.temporary_directory.cleanup()

    def test_reads_profiles_sorted_with_default_first(self):
        write_local_state(
            self.user_data_dir,
            {
                "Profile 10": {"name": "Dez", "user_name": ""},
                "Profile 2": {"name": "Dois", "user_name": "dois@example.com"},
                "Default": {"name": "Pessoal", "user_name": "eu@example.com"},
            },
        )
        profiles = read_profiles(self.user_data_dir)
        self.assertEqual([profile.directory for profile in profiles], ["Default", "Profile 2", "Profile 10"])
        self.assertEqual(profiles[0], BrowserProfile("Default", "Pessoal", "eu@example.com"))

    def test_falls_back_to_directory_name_when_name_missing(self):
        write_local_state(self.user_data_dir, {"Profile 1": {}})
        self.assertEqual(read_profiles(self.user_data_dir), [BrowserProfile("Profile 1", "Profile 1", "")])

    def test_ignores_unsafe_directory_names(self):
        write_local_state(self.user_data_dir, {"../escape": {"name": "x"}, "--flag": {"name": "y"}, "Default": {}})
        self.assertEqual([profile.directory for profile in read_profiles(self.user_data_dir)], ["Default"])

    def test_missing_local_state_raises(self):
        with self.assertRaises(ProfileReadError):
            read_profiles(self.user_data_dir)

    def test_corrupted_local_state_raises(self):
        (self.user_data_dir / "Local State").write_text("{not json", encoding="utf-8")
        with self.assertRaises(ProfileReadError):
            read_profiles(self.user_data_dir)

    def test_unexpected_structure_returns_empty_list(self):
        (self.user_data_dir / "Local State").write_text(json.dumps({"profile": []}), encoding="utf-8")
        self.assertEqual(read_profiles(self.user_data_dir), [])

    def test_profile_directory_exists(self):
        (self.user_data_dir / "Default").mkdir()
        self.assertTrue(profile_directory_exists(self.user_data_dir, "Default"))
        self.assertFalse(profile_directory_exists(self.user_data_dir, "Profile 9"))
        self.assertFalse(profile_directory_exists(self.user_data_dir, ".."))
        self.assertFalse(profile_directory_exists(self.user_data_dir, "Default/../Default"))


if __name__ == "__main__":
    unittest.main()
