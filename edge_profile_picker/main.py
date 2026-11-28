import argparse
import sys
from collections.abc import Callable
from pathlib import Path

from edge_profile_picker import APP_ID, __version__
from edge_profile_picker.browser_launcher import LaunchError, launch_browser, launch_in_profile
from edge_profile_picker.browsers import (
    DEFAULT_BROWSER_ID,
    BrowserSpec,
    browser_spec_or_default,
    detect_installed_browsers,
    resolve_browser_executable,
    suggest_browser_index,
    user_data_dir_for,
)
from edge_profile_picker.config_manager import (
    ROLE_PERSONAL,
    ROLE_WORK,
    ROLES,
    Config,
    ConfigError,
    build_initial_config,
    load_config,
    save_config,
)
from edge_profile_picker.i18n import resolve_language, set_language, translate
from edge_profile_picker.profile_manager import (
    BrowserProfile,
    ProfileReadError,
    open_profile_directories,
    read_profiles,
)
from edge_profile_picker.ui import PickerResult
from edge_profile_picker.url_handler import InvalidUrlError, TargetUrl, parse_target_url

EXIT_OK = 0
EXIT_CANCELLED = 1
EXIT_INVALID_URL = 2
EXIT_LAUNCH_FAILED = 3

ROLE_ICON_NAMES = {
    ROLE_PERSONAL: ("user-identity", "user-home-symbolic", "im-user"),
    ROLE_WORK: ("applications-office-symbolic", "view-calendar-workweek", "applications-office"),
}


def parse_arguments(argv: list[str] | None) -> argparse.Namespace:
    parser = argparse.ArgumentParser(
        prog=APP_ID, description=translate("main.description", app=translate("app.name"))
    )
    parser.add_argument("url", nargs="?", help=translate("main.argument_url"))
    parser.add_argument("--settings", action="store_true", help=translate("main.argument_settings"))
    parser.add_argument("--version", action="version", version=f"%(prog)s {__version__}")
    return parser.parse_args(argv)


def resolve_role(selected_role: str | None, on_cancel: str) -> str | None:
    if selected_role is not None:
        return selected_role
    if on_cancel in ROLES:
        return on_cancel
    return None


def choose_role(
    target: TargetUrl,
    config: Config,
    pick: Callable[[TargetUrl, Config], PickerResult],
    configure: Callable[[Config], Config | None],
) -> tuple[str | None, Config]:
    while True:
        result = pick(target, config)
        if not result.configure_requested:
            return resolve_role(result.role, config.on_cancel), config
        config = configure(config) or config


def read_profiles_safely(config: Config) -> list[BrowserProfile]:
    try:
        return read_profiles(config.user_data_path)
    except ProfileReadError:
        return []


def build_default_config() -> Config:
    installed = detect_installed_browsers()
    if installed:
        browser = installed[suggest_browser_index(installed, ())]
        spec, executable, user_data_dir = browser.spec, browser.executable, browser.user_data_dir
    else:
        spec = browser_spec_or_default(DEFAULT_BROWSER_ID)
        executable, user_data_dir = "", user_data_dir_for(spec)
    try:
        profiles = read_profiles(user_data_dir)
    except ProfileReadError:
        profiles = []
    return build_initial_config(profiles, spec.browser_id, executable, user_data_dir)


LAST_ALPHABETIC_KEY_CODE_POINT = 0x052F


def is_single_key_letter(character: str) -> bool:
    return len(character) == 1 and character.isalpha() and ord(character) <= LAST_ALPHABETIC_KEY_CODE_POINT


def shortcut_keys_for_labels(labels: list[str]) -> list[tuple[str, ...]]:
    initials = [label[:1].upper() for label in labels]
    return [
        (initial,) if is_single_key_letter(initial) and initials.count(initial) == 1 else ()
        for initial in initials
    ]


def browser_not_found_message(spec: BrowserSpec) -> str:
    return translate("main.browser_not_found", browser=spec.name)


def apply_language(config: Config | None) -> None:
    set_language(resolve_language(config.language if config else None))


def load_config_with_error() -> tuple[Config | None, str | None]:
    try:
        return load_config(), None
    except ConfigError as error:
        return None, str(error)


def create_application():
    from PyQt6.QtWidgets import QApplication

    application = QApplication(sys.argv[:1])
    application.setApplicationName(APP_ID)
    application.setApplicationDisplayName(translate("app.name"))
    application.setDesktopFileName(APP_ID)
    return application


def ensure_application():
    from PyQt6.QtWidgets import QApplication

    return QApplication.instance() or create_application()


def show_error(message: str) -> None:
    from PyQt6.QtWidgets import QMessageBox

    ensure_application()
    QMessageBox.critical(None, translate("app.name"), message)


def show_warning(message: str) -> None:
    from PyQt6.QtWidgets import QMessageBox

    ensure_application()
    QMessageBox.warning(None, translate("app.name"), message)


def run_settings(config: Config) -> Config | None:
    from edge_profile_picker.ui.settings_dialog import edit_settings

    updated = edit_settings(config)
    if updated is None:
        return None
    try:
        save_config(updated)
    except OSError as error:
        show_error(translate("main.save_failed", error=error))
        return None
    apply_language(updated)
    return updated


def run_picker(target: TargetUrl, config: Config) -> PickerResult:
    from edge_profile_picker.ui.profile_picker import PickerOption, pick_profile

    profiles_by_directory = {profile.directory: profile for profile in read_profiles_safely(config)}
    slots = [config.slot(role) for role in ROLES]
    labels = [config.display_label(role) for role in ROLES]
    shortcuts = shortcut_keys_for_labels(labels)
    options = []
    for role, slot, label, shortcut_keys in zip(ROLES, slots, labels, shortcuts):
        profile = profiles_by_directory.get(slot.directory)
        detail = (profile.email or profile.name) if profile else translate("settings.not_found", name=slot.directory)
        options.append(
            PickerOption(
                role=role,
                label=label,
                detail=detail,
                icon_names=ROLE_ICON_NAMES[role],
                shortcut_keys=shortcut_keys,
            )
        )
    spec = config.browser_spec
    return pick_profile(target, options, spec.name, spec.icon_name)


def open_in_profile(target: TargetUrl, role: str, config: Config) -> int:
    executable = resolve_browser_executable(config.browser_executable, config.browser_spec)
    if not executable:
        show_error(browser_not_found_message(config.browser_spec))
        return EXIT_LAUNCH_FAILED
    try:
        launch_in_profile(executable, config.user_data_path, config.slot(role).directory, target.url)
    except LaunchError as error:
        show_error(str(error))
        return EXIT_LAUNCH_FAILED
    return EXIT_OK


def open_browser_without_url(config: Config | None) -> int:
    spec = config.browser_spec if config else browser_spec_or_default(DEFAULT_BROWSER_ID)
    executable = resolve_browser_executable(config.browser_executable if config else "", spec)
    if not executable:
        show_error(browser_not_found_message(spec))
        return EXIT_LAUNCH_FAILED
    try:
        launch_browser(executable)
    except LaunchError as error:
        show_error(str(error))
        return EXIT_LAUNCH_FAILED
    return EXIT_OK


def single_open_role(
    config: Config,
    open_directories: Callable[[Path], set[str]] | None = None,
) -> str | None:
    if not config.open_in_only_open_profile:
        return None
    directories = (open_directories or open_profile_directories)(config.user_data_path)
    open_roles = [role for role in ROLES if config.slot(role).directory in directories]
    return open_roles[0] if len(open_roles) == 1 else None


def run(argv: list[str] | None = None) -> int:
    config, config_error = load_config_with_error()
    apply_language(config)
    arguments = parse_arguments(sys.argv[1:] if argv is None else argv)

    if not arguments.url and not arguments.settings:
        return open_browser_without_url(config)

    target = None
    invalid_url_message = None
    if arguments.url and not arguments.settings:
        try:
            target = parse_target_url(arguments.url)
        except InvalidUrlError as error:
            invalid_url_message = translate("main.invalid_link", error=error, url=arguments.url)

    if target is not None and config is not None:
        only_open_role = single_open_role(config)
        if only_open_role is not None:
            return open_in_profile(target, only_open_role, config)

    application = create_application()

    if invalid_url_message:
        show_warning(invalid_url_message)
        return EXIT_INVALID_URL

    if config_error:
        show_warning(translate("main.review_settings", error=config_error))

    if config is None or target is None:
        config = run_settings(config or build_default_config())
        if config is None:
            return EXIT_CANCELLED if target else EXIT_OK
        if target is None:
            return EXIT_OK

    role, config = choose_role(target, config, run_picker, run_settings)
    if role is None:
        return EXIT_CANCELLED

    exit_code = open_in_profile(target, role, config)
    application.processEvents()
    return exit_code
