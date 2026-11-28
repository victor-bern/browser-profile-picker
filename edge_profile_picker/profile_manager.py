import json
import os
import re
import socket
from collections.abc import Callable
from dataclasses import dataclass
from pathlib import Path

from edge_profile_picker.i18n import translate

LOCAL_STATE_FILE_NAME = "Local State"
SINGLETON_LOCK_FILE_NAME = "SingletonLock"
NUMBERED_PROFILE_PATTERN = re.compile(r"^Profile (\d+)$")


class ProfileReadError(Exception):
    pass


@dataclass(frozen=True)
class BrowserProfile:
    directory: str
    name: str
    email: str

    @property
    def description(self) -> str:
        if self.email:
            return f"{self.name} — {self.email} ({self.directory})"
        return f"{self.name} ({self.directory})"


def _profile_sort_key(profile: BrowserProfile) -> tuple[int, int, str]:
    if profile.directory == "Default":
        return (0, 0, profile.directory)
    numbered = NUMBERED_PROFILE_PATTERN.match(profile.directory)
    if numbered:
        return (1, int(numbered.group(1)), profile.directory)
    return (2, 0, profile.directory)


def _read_profile_section(user_data_dir: Path) -> dict:
    local_state_path = Path(user_data_dir).expanduser() / LOCAL_STATE_FILE_NAME
    try:
        local_state = json.loads(local_state_path.read_text(encoding="utf-8"))
    except FileNotFoundError as error:
        raise ProfileReadError(translate("profiles.file_missing", path=local_state_path)) from error
    except (OSError, UnicodeDecodeError, json.JSONDecodeError) as error:
        raise ProfileReadError(translate("profiles.read_failed", path=local_state_path, error=error)) from error

    profile_section = local_state.get("profile") if isinstance(local_state, dict) else None
    return profile_section if isinstance(profile_section, dict) else {}


def read_profiles(user_data_dir: Path) -> list[BrowserProfile]:
    info_cache = _read_profile_section(user_data_dir).get("info_cache")
    if not isinstance(info_cache, dict):
        return []

    profiles = [
        BrowserProfile(
            directory=directory,
            name=str(info.get("name") or directory),
            email=str(info.get("user_name") or ""),
        )
        for directory, info in info_cache.items()
        if isinstance(info, dict) and is_safe_profile_directory_name(directory)
    ]
    return sorted(profiles, key=_profile_sort_key)


def is_safe_profile_directory_name(directory: str) -> bool:
    return (
        bool(directory)
        and directory not in {".", ".."}
        and "/" not in directory
        and "\0" not in directory
        and not directory.startswith("-")
    )


def profile_directory_exists(user_data_dir: Path, directory: str) -> bool:
    if not is_safe_profile_directory_name(directory):
        return False
    return (Path(user_data_dir).expanduser() / directory).is_dir()


def process_exists(pid: int) -> bool:
    try:
        os.kill(pid, 0)
    except ProcessLookupError:
        return False
    except PermissionError:
        return True
    return True


def browser_is_running(
    user_data_dir: Path,
    hostname: str | None = None,
    pid_exists: Callable[[int], bool] = process_exists,
) -> bool:
    try:
        lock_target = os.readlink(Path(user_data_dir).expanduser() / SINGLETON_LOCK_FILE_NAME)
    except OSError:
        return False
    lock_hostname, _, pid = lock_target.rpartition("-")
    if lock_hostname != (hostname or socket.gethostname()) or not pid.isdigit():
        return False
    return pid_exists(int(pid))


def read_active_profile_directories(user_data_dir: Path) -> set[str]:
    try:
        active = _read_profile_section(user_data_dir).get("last_active_profiles")
    except ProfileReadError:
        return set()
    if not isinstance(active, list):
        return set()
    return {directory for directory in active if isinstance(directory, str)}


def open_profile_directories(
    user_data_dir: Path,
    is_running: Callable[[Path], bool] = browser_is_running,
) -> set[str]:
    if not is_running(user_data_dir):
        return set()
    return read_active_profile_directories(user_data_dir)
