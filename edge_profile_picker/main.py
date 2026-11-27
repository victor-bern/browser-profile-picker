import argparse
import sys
from collections.abc import Callable

from edge_profile_picker import APP_ID, APP_NAME, __version__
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
from edge_profile_picker.profile_manager import BrowserProfile, ProfileReadError, read_profiles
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
        prog=APP_ID, description=f"{APP_NAME}: escolha o perfil do navegador para cada link."
    )
    parser.add_argument("url", nargs="?", help="endereço http:// ou https:// a abrir")
    parser.add_argument("--settings", action="store_true", help="abrir a tela de configuração")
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


def shortcut_keys_for_labels(labels: list[str]) -> list[tuple[str, ...]]:
    initials = [label[:1].upper() for label in labels]
    return [
        (initial,) if initial.isalpha() and initials.count(initial) == 1 else ()
        for initial in initials
    ]


def browser_not_found_message(spec: BrowserSpec) -> str:
    return f"O {spec.name} não foi encontrado. Abra a configuração e escolha o navegador."


def create_application():
    from PyQt6.QtWidgets import QApplication

    application = QApplication(sys.argv[:1])
    application.setApplicationName(APP_ID)
    application.setApplicationDisplayName(APP_NAME)
    application.setDesktopFileName(APP_ID)
    return application


def show_error(message: str) -> None:
    from PyQt6.QtWidgets import QMessageBox

    QMessageBox.critical(None, APP_NAME, message)


def show_warning(message: str) -> None:
    from PyQt6.QtWidgets import QMessageBox

    QMessageBox.warning(None, APP_NAME, message)


def run_settings(config: Config) -> Config | None:
    from edge_profile_picker.ui.settings_dialog import edit_settings

    updated = edit_settings(config)
    if updated is None:
        return None
    try:
        save_config(updated)
    except OSError as error:
        show_error(f"Não foi possível salvar a configuração: {error}")
        return None
    return updated


def run_picker(target: TargetUrl, config: Config) -> PickerResult:
    from edge_profile_picker.ui.profile_picker import PickerOption, pick_profile

    profiles_by_directory = {profile.directory: profile for profile in read_profiles_safely(config)}
    slots = [config.slot(role) for role in ROLES]
    shortcuts = shortcut_keys_for_labels([slot.label for slot in slots])
    options = []
    for role, slot, shortcut_keys in zip(ROLES, slots, shortcuts):
        profile = profiles_by_directory.get(slot.directory)
        detail = (profile.email or profile.name) if profile else f"{slot.directory} (não encontrado)"
        options.append(
            PickerOption(
                role=role,
                label=slot.label,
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


def load_config_quietly() -> Config | None:
    try:
        return load_config()
    except ConfigError:
        return None


def open_browser_without_url() -> int:
    config = load_config_quietly()
    spec = config.browser_spec if config else browser_spec_or_default(DEFAULT_BROWSER_ID)
    executable = resolve_browser_executable(config.browser_executable if config else "", spec)
    if not executable:
        create_application()
        show_error(browser_not_found_message(spec))
        return EXIT_LAUNCH_FAILED
    try:
        launch_browser(executable)
    except LaunchError as error:
        create_application()
        show_error(str(error))
        return EXIT_LAUNCH_FAILED
    return EXIT_OK


def run(argv: list[str] | None = None) -> int:
    arguments = parse_arguments(sys.argv[1:] if argv is None else argv)

    if not arguments.url and not arguments.settings:
        return open_browser_without_url()

    target = None
    invalid_url_message = None
    if arguments.url and not arguments.settings:
        try:
            target = parse_target_url(arguments.url)
        except InvalidUrlError as error:
            invalid_url_message = f"O link não pode ser aberto: {error}\n\n{arguments.url}"

    application = create_application()

    if invalid_url_message:
        show_warning(invalid_url_message)
        return EXIT_INVALID_URL

    try:
        config = load_config()
    except ConfigError as error:
        show_warning(f"{error}\n\nRevise a configuração.")
        config = None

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
