import subprocess
import tempfile
import unittest
from pathlib import Path
from unittest import mock

from edge_profile_picker.browser_launcher import (
    LaunchError,
    build_launch_command,
    launch_browser,
    launch_in_profile,
)


class BuildLaunchCommandTests(unittest.TestCase):
    def test_command_uses_profile_directory_and_separator(self):
        command = build_launch_command("/usr/bin/microsoft-edge-stable", "Profile 1", "https://example.com/")
        self.assertEqual(
            command,
            ["/usr/bin/microsoft-edge-stable", "--profile-directory=Profile 1", "--", "https://example.com/"],
        )

    def test_command_never_sets_user_data_dir(self):
        command = build_launch_command("edge", "Default", "https://example.com/")
        self.assertFalse(any(argument.startswith("--user-data-dir") for argument in command))


class LaunchInProfileTests(unittest.TestCase):
    def setUp(self):
        self.temporary_directory = tempfile.TemporaryDirectory()
        self.user_data_dir = Path(self.temporary_directory.name)
        (self.user_data_dir / "Profile 1").mkdir()

    def tearDown(self):
        self.temporary_directory.cleanup()

    def test_launches_detached_without_shell(self):
        popen = mock.Mock()
        launch_in_profile("/usr/bin/edge", self.user_data_dir, "Profile 1", "https://example.com/", popen=popen)
        popen.assert_called_once()
        arguments, keyword_arguments = popen.call_args
        self.assertEqual(arguments[0], ["/usr/bin/edge", "--profile-directory=Profile 1", "--", "https://example.com/"])
        self.assertNotIn("shell", keyword_arguments)
        self.assertTrue(keyword_arguments["start_new_session"])
        self.assertIs(keyword_arguments["stdin"], subprocess.DEVNULL)

    def test_missing_profile_raises_and_does_not_launch(self):
        popen = mock.Mock()
        with self.assertRaises(LaunchError):
            launch_in_profile("/usr/bin/edge", self.user_data_dir, "Profile 7", "https://example.com/", popen=popen)
        popen.assert_not_called()

    def test_os_error_becomes_launch_error(self):
        popen = mock.Mock(side_effect=FileNotFoundError("missing"))
        with self.assertRaises(LaunchError):
            launch_in_profile("/missing/edge", self.user_data_dir, "Profile 1", "https://example.com/", popen=popen)


class LaunchBrowserTests(unittest.TestCase):
    def test_launches_edge_without_profile_or_url(self):
        popen = mock.Mock()
        launch_browser("/usr/bin/edge", popen=popen)
        self.assertEqual(popen.call_args.args[0], ["/usr/bin/edge"])
        self.assertTrue(popen.call_args.kwargs["start_new_session"])

    def test_os_error_becomes_launch_error(self):
        with self.assertRaises(LaunchError):
            launch_browser("/missing/edge", popen=mock.Mock(side_effect=PermissionError("denied")))


if __name__ == "__main__":
    unittest.main()
