import subprocess
from collections.abc import Callable
from pathlib import Path

from edge_profile_picker.i18n import translate
from edge_profile_picker.profile_manager import profile_directory_exists


class LaunchError(Exception):
    pass


def build_launch_command(executable: str, profile_directory: str, url: str) -> list[str]:
    return [executable, f"--profile-directory={profile_directory}", "--", url]


def launch_in_profile(
    executable: str,
    user_data_dir: Path,
    profile_directory: str,
    url: str,
    popen: Callable[..., object] = subprocess.Popen,
) -> None:
    if not profile_directory_exists(user_data_dir, profile_directory):
        raise LaunchError(
            translate(
                "launch.profile_missing",
                directory=profile_directory,
                user_data_dir=Path(user_data_dir).expanduser(),
            )
        )

    spawn_detached(build_launch_command(executable, profile_directory, url), popen)


def launch_browser(executable: str, popen: Callable[..., object] = subprocess.Popen) -> None:
    spawn_detached([executable], popen)


def spawn_detached(command: list[str], popen: Callable[..., object] = subprocess.Popen) -> None:
    try:
        popen(
            command,
            stdin=subprocess.DEVNULL,
            stdout=subprocess.DEVNULL,
            stderr=subprocess.DEVNULL,
            close_fds=True,
            start_new_session=True,
        )
    except OSError as error:
        raise LaunchError(translate("launch.failed", command=command[0], error=error)) from error
