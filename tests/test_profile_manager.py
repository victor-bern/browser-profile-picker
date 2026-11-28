import json
import os
import socket
import tempfile
import unittest
from pathlib import Path

from edge_profile_picker.profile_manager import (
    browser_is_running,
    open_profile_directories,
    read_active_profile_directories,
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


class OpenProfilesTests(unittest.TestCase):
    def setUp(self):
        self.temporary_directory = tempfile.TemporaryDirectory()
        self.user_data_dir = Path(self.temporary_directory.name)

    def tearDown(self):
        self.temporary_directory.cleanup()

    def write_local_state(self, profile_section: object) -> None:
        (self.user_data_dir / "Local State").write_text(json.dumps({"profile": profile_section}), encoding="utf-8")

    def lock(self, target: str) -> None:
        (self.user_data_dir / "SingletonLock").symlink_to(target)

    def test_running_when_lock_points_to_live_process_on_this_host(self):
        self.lock(f"{socket.gethostname()}-{os.getpid()}")
        self.assertTrue(browser_is_running(self.user_data_dir))

    def test_hostname_with_dashes_is_supported(self):
        self.lock("my-laptop-123")
        self.assertTrue(browser_is_running(self.user_data_dir, hostname="my-laptop", pid_exists=lambda pid: pid == 123))

    def test_not_running_when_process_is_gone(self):
        self.lock("host-4242")
        self.assertFalse(browser_is_running(self.user_data_dir, hostname="host", pid_exists=lambda pid: False))

    def test_not_running_when_lock_belongs_to_another_host(self):
        self.lock(f"other-host-{os.getpid()}")
        self.assertFalse(browser_is_running(self.user_data_dir, hostname="this-host"))

    def test_not_running_without_lock_or_with_invalid_lock(self):
        self.assertFalse(browser_is_running(self.user_data_dir))
        self.lock("garbage")
        self.assertFalse(browser_is_running(self.user_data_dir, hostname="garbage"))

    def test_reads_last_active_profiles(self):
        self.write_local_state({"last_active_profiles": ["Profile 1", "Default", 7]})
        self.assertEqual(read_active_profile_directories(self.user_data_dir), {"Profile 1", "Default"})

    def test_missing_or_invalid_active_list_is_empty(self):
        self.assertEqual(read_active_profile_directories(self.user_data_dir), set())
        self.write_local_state({})
        self.assertEqual(read_active_profile_directories(self.user_data_dir), set())
        self.write_local_state({"last_active_profiles": "Default"})
        self.assertEqual(read_active_profile_directories(self.user_data_dir), set())

    def test_stale_list_is_ignored_when_browser_is_not_running(self):
        self.write_local_state({"last_active_profiles": ["Default"]})
        self.assertEqual(open_profile_directories(self.user_data_dir, is_running=lambda path: False), set())
        self.assertEqual(open_profile_directories(self.user_data_dir, is_running=lambda path: True), {"Default"})


if __name__ == "__main__":
    unittest.main()
