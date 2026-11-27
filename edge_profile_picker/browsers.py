import os
import shutil
from collections.abc import Callable, Iterable
from dataclasses import dataclass, field
from pathlib import Path

from edge_profile_picker.profile_manager import LOCAL_STATE_FILE_NAME


@dataclass(frozen=True)
class BrowserSpec:
    browser_id: str
    name: str
    executable_names: tuple[str, ...]
    config_dir_name: str
    desktop_file_names: tuple[str, ...]
    icon_name: str
    fallback_paths: tuple[Path, ...] = field(default=())


KNOWN_BROWSERS = (
    BrowserSpec(
        "microsoft-edge",
        "Microsoft Edge",
        ("microsoft-edge-stable", "microsoft-edge"),
        "microsoft-edge",
        ("microsoft-edge.desktop", "com.microsoft.Edge.desktop"),
        "microsoft-edge",
        (Path("/opt/microsoft/msedge/microsoft-edge"),),
    ),
    BrowserSpec(
        "microsoft-edge-beta",
        "Microsoft Edge Beta",
        ("microsoft-edge-beta",),
        "microsoft-edge-beta",
        ("microsoft-edge-beta.desktop",),
        "microsoft-edge-beta",
        (Path("/opt/microsoft/msedge-beta/microsoft-edge"),),
    ),
    BrowserSpec(
        "microsoft-edge-dev",
        "Microsoft Edge Dev",
        ("microsoft-edge-dev",),
        "microsoft-edge-dev",
        ("microsoft-edge-dev.desktop",),
        "microsoft-edge-dev",
        (Path("/opt/microsoft/msedge-dev/microsoft-edge"),),
    ),
    BrowserSpec(
        "google-chrome",
        "Google Chrome",
        ("google-chrome-stable", "google-chrome"),
        "google-chrome",
        ("google-chrome.desktop",),
        "google-chrome",
        (Path("/opt/google/chrome/google-chrome"),),
    ),
    BrowserSpec(
        "google-chrome-beta",
        "Google Chrome Beta",
        ("google-chrome-beta",),
        "google-chrome-beta",
        ("google-chrome-beta.desktop",),
        "google-chrome-beta",
    ),
    BrowserSpec(
        "google-chrome-unstable",
        "Google Chrome Dev",
        ("google-chrome-unstable",),
        "google-chrome-unstable",
        ("google-chrome-unstable.desktop",),
        "google-chrome-unstable",
    ),
    BrowserSpec(
        "chromium",
        "Chromium",
        ("chromium", "chromium-browser"),
        "chromium",
        ("chromium.desktop", "chromium-browser.desktop"),
        "chromium",
    ),
    BrowserSpec(
        "brave",
        "Brave",
        ("brave", "brave-browser", "brave-browser-stable"),
        "BraveSoftware/Brave-Browser",
        ("brave-browser.desktop", "brave.desktop"),
        "brave-browser",
        (Path("/opt/brave.com/brave/brave-browser"),),
    ),
    BrowserSpec(
        "vivaldi",
        "Vivaldi",
        ("vivaldi-stable", "vivaldi"),
        "vivaldi",
        ("vivaldi-stable.desktop", "vivaldi.desktop"),
        "vivaldi",
        (Path("/opt/vivaldi/vivaldi"),),
    ),
    BrowserSpec(
        "thorium",
        "Thorium",
        ("thorium-browser",),
        "thorium",
        ("thorium-browser.desktop",),
        "thorium-browser",
    ),
)
DEFAULT_BROWSER_ID = "microsoft-edge"
UNSUPPORTED_BROWSER_EXECUTABLES = ("firefox", "librewolf", "floorp", "zen-browser", "waterfox", "epiphany")


@dataclass(frozen=True)
class InstalledBrowser:
    spec: BrowserSpec
    executable: str
    user_data_dir: Path

    @property
    def has_profiles(self) -> bool:
        return (self.user_data_dir / LOCAL_STATE_FILE_NAME).is_file()


def browser_spec(browser_id: str) -> BrowserSpec | None:
    return next((spec for spec in KNOWN_BROWSERS if spec.browser_id == browser_id), None)


def browser_spec_or_default(browser_id: str) -> BrowserSpec:
    return browser_spec(browser_id) or browser_spec(DEFAULT_BROWSER_ID)


def browser_spec_for_desktop_file(desktop_file_name: str) -> BrowserSpec | None:
    return next((spec for spec in KNOWN_BROWSERS if desktop_file_name in spec.desktop_file_names), None)


def user_data_dir_for(spec: BrowserSpec, environment: dict[str, str] | None = None) -> Path:
    environment = os.environ if environment is None else environment
    config_home = environment.get("XDG_CONFIG_HOME") or str(Path.home() / ".config")
    return Path(config_home) / spec.config_dir_name


def _is_executable_file(path: Path) -> bool:
    return path.is_file() and os.access(path, os.X_OK)


def find_executable(spec: BrowserSpec, which: Callable[[str], str | None] = shutil.which) -> str | None:
    for executable_name in spec.executable_names:
        resolved = which(executable_name)
        if resolved:
            return resolved
    for fallback_path in spec.fallback_paths:
        if _is_executable_file(fallback_path):
            return str(fallback_path)
    return None


def resolve_browser_executable(
    preferred: str | None,
    spec: BrowserSpec,
    which: Callable[[str], str | None] = shutil.which,
) -> str | None:
    if preferred:
        preferred_path = Path(preferred).expanduser()
        if preferred_path.is_absolute():
            if _is_executable_file(preferred_path):
                return str(preferred_path)
        else:
            resolved = which(preferred)
            if resolved:
                return resolved
    return find_executable(spec, which)


def detect_installed_browsers(
    which: Callable[[str], str | None] = shutil.which,
    environment: dict[str, str] | None = None,
    specs: Iterable[BrowserSpec] = KNOWN_BROWSERS,
) -> list[InstalledBrowser]:
    installed = []
    seen_executables = set()
    for spec in specs:
        executable = find_executable(spec, which)
        if not executable:
            continue
        real_executable = os.path.realpath(executable)
        if real_executable in seen_executables:
            continue
        seen_executables.add(real_executable)
        installed.append(InstalledBrowser(spec, executable, user_data_dir_for(spec, environment)))
    return installed


def detect_unsupported_browsers(which: Callable[[str], str | None] = shutil.which) -> list[str]:
    return [name for name in UNSUPPORTED_BROWSER_EXECUTABLES if which(name)]


def suggest_browser_index(installed: list[InstalledBrowser], preferred_desktop_files: Iterable[str]) -> int:
    for desktop_file_name in preferred_desktop_files:
        spec = browser_spec_for_desktop_file(desktop_file_name)
        for index, browser in enumerate(installed):
            if spec is not None and browser.spec == spec:
                return index
    for index, browser in enumerate(installed):
        if browser.has_profiles:
            return index
    return 0
