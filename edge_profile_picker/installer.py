import argparse
import json
import os
import shlex
import shutil
import subprocess
import sys
from collections.abc import Callable
from dataclasses import dataclass
from pathlib import Path

from edge_profile_picker import APP_ID
from edge_profile_picker.browsers import (
    KNOWN_BROWSERS,
    InstalledBrowser,
    detect_installed_browsers,
    detect_unsupported_browsers,
    suggest_browser_index,
)
from edge_profile_picker.config_manager import (
    ROLE_PERSONAL,
    ROLE_WORK,
    ROLES,
    Config,
    ConfigError,
    build_initial_config,
    default_role_label,
    load_config,
    save_config,
)
from edge_profile_picker.i18n import (
    DESKTOP_LOCALE_CODES,
    FALLBACK_LANGUAGE,
    is_yes,
    resolve_language,
    set_language,
    translate,
)
from edge_profile_picker.profile_manager import BrowserProfile, ProfileReadError, read_profiles

DESKTOP_FILE_NAME = f"{APP_ID}.desktop"
GENERIC_BROWSER_ICON = "web-browser"
URL_SCHEME_MIME_TYPES = ("x-scheme-handler/http", "x-scheme-handler/https")
KDE_BROWSER_KEY = "kdeglobals:General/BrowserApplication"
PACKAGE_NAME = "edge_profile_picker"


@dataclass(frozen=True)
class CommandResult:
    returncode: int
    stdout: str


CommandRunner = Callable[[list[str]], CommandResult | None]


def run_command(arguments: list[str]) -> CommandResult | None:
    try:
        completed = subprocess.run(arguments, capture_output=True, text=True, check=False, timeout=30)
    except (FileNotFoundError, subprocess.TimeoutExpired):
        return None
    return CommandResult(completed.returncode, completed.stdout)


@dataclass(frozen=True)
class InstallPaths:
    home: Path
    data_home: Path
    config_home: Path
    state_home: Path
    bin_dir: Path

    @classmethod
    def from_environment(cls, environment: dict[str, str] | None = None) -> "InstallPaths":
        environment = os.environ if environment is None else environment
        home = Path(environment.get("HOME") or Path.home())
        return cls(
            home=home,
            data_home=Path(environment.get("XDG_DATA_HOME") or home / ".local" / "share"),
            config_home=Path(environment.get("XDG_CONFIG_HOME") or home / ".config"),
            state_home=Path(environment.get("XDG_STATE_HOME") or home / ".local" / "state"),
            bin_dir=home / ".local" / "bin",
        )

    @property
    def app_dir(self) -> Path:
        return self.data_home / APP_ID

    @property
    def applications_dir(self) -> Path:
        return self.data_home / "applications"

    @property
    def desktop_file(self) -> Path:
        return self.applications_dir / DESKTOP_FILE_NAME

    @property
    def launcher(self) -> Path:
        return self.bin_dir / APP_ID

    @property
    def state_dir(self) -> Path:
        return self.state_home / APP_ID

    @property
    def backup_file(self) -> Path:
        return self.state_dir / "previous_handlers.json"

    @property
    def config_file(self) -> Path:
        return self.config_home / APP_ID / "config.toml"

    @property
    def config_dir(self) -> Path:
        return self.config_home / APP_ID


def quote_desktop_exec_argument(argument: str) -> str:
    escaped = argument.replace("%", "%%")
    if not any(character in escaped for character in ' \t\n"\'\\><~|&;$*?#()`'):
        return escaped
    for special in ("\\", '"', "`", "$"):
        escaped = escaped.replace(special, "\\" + special)
    return f'"{escaped}"'.replace("\\", "\\\\")


def localized_desktop_keys(key: str, message_key: str) -> list[str]:
    lines = [f"{key}={translate(message_key, FALLBACK_LANGUAGE)}"]
    for language, locale_codes in DESKTOP_LOCALE_CODES.items():
        for locale_code in locale_codes:
            lines.append(f"{key}[{locale_code}]={translate(message_key, language)}")
    return lines


def render_desktop_entry(launcher: Path, icon_name: str = GENERIC_BROWSER_ICON) -> str:
    executable = quote_desktop_exec_argument(str(launcher))
    return "\n".join(
        [
            "[Desktop Entry]",
            "Type=Application",
            "Version=1.5",
            *localized_desktop_keys("Name", "app.name"),
            *localized_desktop_keys("GenericName", "app.generic_name"),
            *localized_desktop_keys("Comment", "app.comment"),
            f"Exec={executable} -- %u",
            f"Icon={icon_name}",
            "Terminal=false",
            "Categories=Network;WebBrowser;",
            "MimeType=x-scheme-handler/http;x-scheme-handler/https;",
            "StartupNotify=true",
            f"StartupWMClass={APP_ID}",
            "Keywords=browser;profile;chromium;edge;chrome;brave;vivaldi;",
            "Actions=settings;",
            "",
            "[Desktop Action settings]",
            *localized_desktop_keys("Name", "app.configure_action"),
            f"Exec={executable} --settings",
            "",
        ]
    )


def render_launcher_script(app_dir: Path, python_executable: str) -> str:
    return "\n".join(
        [
            "#!/bin/sh",
            f"PYTHONPATH={shlex.quote(str(app_dir))}${{PYTHONPATH:+:$PYTHONPATH}}",
            "export PYTHONPATH",
            f'exec {shlex.quote(python_executable)} -m {PACKAGE_NAME} "$@"',
            "",
        ]
    )


def _command_output(runner: CommandRunner, arguments: list[str]) -> str:
    result = runner(arguments)
    if result is None or result.returncode != 0:
        return ""
    return result.stdout.strip()


def query_current_handlers(runner: CommandRunner) -> dict[str, str]:
    handlers = {
        mime_type: _command_output(runner, ["xdg-mime", "query", "default", mime_type])
        for mime_type in URL_SCHEME_MIME_TYPES
    }
    handlers[KDE_BROWSER_KEY] = _command_output(
        runner, ["kreadconfig6", "--file", "kdeglobals", "--group", "General", "--key", "BrowserApplication"]
    )
    return handlers


def _run_checked(runner: CommandRunner, arguments: list[str], output: Callable[[str], None]) -> bool:
    result = runner(arguments)
    if result is None:
        output(translate("installer.command_missing", command=arguments[0]))
        return False
    if result.returncode != 0:
        output(translate("installer.command_failed", command=shlex.join(arguments)))
        return False
    return True


def refresh_desktop_caches(paths: InstallPaths, runner: CommandRunner, output: Callable[[str], None]) -> None:
    if paths.applications_dir.is_dir():
        _run_checked(runner, ["update-desktop-database", str(paths.applications_dir)], output)
    _run_checked(runner, ["kbuildsycoca6"], output)


def set_url_handlers(desktop_file_name: str, runner: CommandRunner, output: Callable[[str], None]) -> bool:
    return _run_checked(runner, ["xdg-mime", "default", desktop_file_name, *URL_SCHEME_MIME_TYPES], output)


def set_kde_browser(value: str, runner: CommandRunner, output: Callable[[str], None]) -> bool:
    base = ["kwriteconfig6", "--file", "kdeglobals", "--group", "General", "--key", "BrowserApplication"]
    if value:
        return _run_checked(runner, [*base, value], output)
    return _run_checked(runner, [*base, "--delete"], output)


def load_backup(paths: InstallPaths) -> dict[str, str]:
    try:
        data = json.loads(paths.backup_file.read_text(encoding="utf-8"))
    except (FileNotFoundError, OSError, json.JSONDecodeError):
        return {}
    if not isinstance(data, dict):
        return {}
    return {key: value for key, value in data.items() if isinstance(key, str) and isinstance(value, str)}


def write_backup(paths: InstallPaths, handlers: dict[str, str]) -> None:
    paths.state_dir.mkdir(parents=True, exist_ok=True)
    paths.backup_file.write_text(json.dumps(handlers, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")


def merge_backup(existing_backup: dict[str, str], current_handlers: dict[str, str]) -> dict[str, str]:
    merged = dict(existing_backup)
    for key, value in current_handlers.items():
        if value != DESKTOP_FILE_NAME:
            merged[key] = value
    return merged


def copy_package(source_package_dir: Path, paths: InstallPaths) -> None:
    destination = paths.app_dir / PACKAGE_NAME
    if destination.exists():
        shutil.rmtree(destination)
    paths.app_dir.mkdir(parents=True, exist_ok=True)
    shutil.copytree(source_package_dir, destination, ignore=shutil.ignore_patterns("__pycache__", "*.pyc"))


def write_launcher(paths: InstallPaths, python_executable: str) -> None:
    paths.bin_dir.mkdir(parents=True, exist_ok=True)
    paths.launcher.write_text(render_launcher_script(paths.app_dir, python_executable), encoding="utf-8")
    paths.launcher.chmod(0o755)


def write_desktop_entry(paths: InstallPaths, icon_name: str) -> None:
    paths.applications_dir.mkdir(parents=True, exist_ok=True)
    paths.desktop_file.write_text(render_desktop_entry(paths.launcher, icon_name), encoding="utf-8")


Question = Callable[[str, str], str]
MAX_QUESTION_ATTEMPTS = 3


def ask_number(
    question: str,
    suggested: int,
    count: int,
    ask: Question,
    output: Callable[[str], None],
    rejection_reason: Callable[[int], str | None] = lambda number: None,
) -> int:
    for _ in range(MAX_QUESTION_ATTEMPTS):
        answer = ask(question, str(suggested)).strip() or str(suggested)
        if not (answer.isdigit() and 1 <= int(answer) <= count):
            output(translate("installer.enter_number", count=count))
            continue
        reason = rejection_reason(int(answer))
        if reason is None:
            return int(answer)
        output(f"  {reason}")
    output(translate("installer.using_suggestion", number=suggested))
    return suggested


def choose_browser(
    installed: list[InstalledBrowser],
    suggested_index: int,
    ask: Question | None,
    output: Callable[[str], None],
) -> InstalledBrowser:
    if len(installed) == 1:
        output(translate("installer.browser_found", browser=installed[0].spec.name, executable=installed[0].executable))
        return installed[0]

    output(translate("installer.browsers_found"))
    for number, browser in enumerate(installed, start=1):
        note = "" if browser.has_profiles else translate("installer.no_profiles_yet")
        output(f"  {number}) {browser.spec.name} ({browser.executable}){note}")
    if ask is None:
        chosen = installed[suggested_index]
        output(translate("installer.using_browser", browser=chosen.spec.name))
        return chosen
    number = ask_number(translate("installer.which_browser"), suggested_index + 1, len(installed), ask, output)
    return installed[number - 1]


def choose_profile_roles(
    config: Config,
    profiles: list[BrowserProfile],
    ask: Question,
    output: Callable[[str], None],
) -> Config:
    if len(profiles) < 2:
        return config

    output(translate("installer.profiles_found", browser=config.browser_spec.name))
    for number, profile in enumerate(profiles, start=1):
        output(f"  {number}) {profile.description}")

    numbers_by_directory = {profile.directory: number for number, profile in enumerate(profiles, start=1)}
    taken_directories: set[str] = set()

    def already_taken(number: int) -> str | None:
        if profiles[number - 1].directory in taken_directories:
            return translate("installer.profile_taken")
        return None

    for role in ROLES:
        slot = config.profiles[role]
        suggested = numbers_by_directory.get(slot.directory)
        if suggested is None or slot.directory in taken_directories:
            suggested = next(
                number for number, profile in enumerate(profiles, start=1) if profile.directory not in taken_directories
            )
        number = ask_number(translate("installer.which_profile", label=config.display_label(role)), suggested, len(profiles), ask, output, already_taken)
        slot.directory = profiles[number - 1].directory
        taken_directories.add(slot.directory)
    return config


def read_profiles_with_warning(browser: InstalledBrowser, output: Callable[[str], None]) -> list[BrowserProfile]:
    try:
        profiles = read_profiles(browser.user_data_dir)
    except ProfileReadError:
        profiles = []
    if len(profiles) < 2:
        output(
            translate(
                "installer.few_profiles",
                browser=browser.spec.name,
                count=len(profiles),
                personal=default_role_label(ROLE_PERSONAL),
                work=default_role_label(ROLE_WORK),
            )
        )
    return profiles


def prepare_config(
    paths: InstallPaths,
    installed: list[InstalledBrowser],
    preferred_desktop_files: list[str],
    output: Callable[[str], None],
    ask: Question | None = None,
    reconfigure: bool = False,
) -> tuple[Config | None, bool]:
    try:
        existing = load_config(paths.config_file)
    except ConfigError as error:
        output(translate("installer.invalid_config_kept", error=error))
        return None, False
    if existing is not None and not (reconfigure and ask and installed):
        output(translate("installer.config_kept", path=paths.config_file))
        return existing, False

    suggested_index = suggest_browser_index(installed, preferred_desktop_files)
    if existing is not None:
        suggested_index = next(
            (index for index, browser in enumerate(installed) if browser.spec.browser_id == existing.browser),
            suggested_index,
        )
    browser = choose_browser(installed, suggested_index, ask, output)
    profiles = read_profiles_with_warning(browser, output)

    if existing is None:
        config = build_initial_config(profiles, browser.spec.browser_id, browser.executable, browser.user_data_dir)
    elif existing.browser == browser.spec.browser_id:
        config = existing
    else:
        config = build_initial_config(profiles, browser.spec.browser_id, browser.executable, browser.user_data_dir)
        config.on_cancel = existing.on_cancel
        config.remember_domains = existing.remember_domains
        for role in ROLES:
            config.profiles[role].label = existing.profiles[role].label

    if ask:
        config = choose_profile_roles(config, profiles, ask, output)
    return config, True


def describe_mapping(config: Config, output: Callable[[str], None]) -> None:
    output(f"    {translate('installer.mapping_browser', browser=config.browser_spec.name)}")
    for role in ROLES:
        slot = config.profiles[role]
        output(f"    {config.display_label(role)}: {slot.directory}")


def describe_handler(value: str) -> str:
    return value or translate("installer.none")


def report_no_supported_browser(output: Callable[[str], None]) -> None:
    output(translate("installer.no_browser"))
    output(translate("installer.supported", browsers=", ".join(spec.name for spec in KNOWN_BROWSERS)))
    unsupported = detect_unsupported_browsers()
    if unsupported:
        output(translate("installer.unsupported_found", browsers=", ".join(unsupported)))
    output(translate("installer.nothing_changed"))


def install(
    paths: InstallPaths,
    source_package_dir: Path,
    runner: CommandRunner = run_command,
    confirm: Callable[[str], bool] = lambda question: True,
    output: Callable[[str], None] = print,
    python_executable: str = sys.executable,
    ask: Question | None = None,
    reconfigure: bool = False,
) -> int:
    installed = detect_installed_browsers(environment={"XDG_CONFIG_HOME": str(paths.config_home)})
    if not installed and not paths.config_file.exists():
        report_no_supported_browser(output)
        return 1

    current_handlers = query_current_handlers(runner)
    previous_backup = load_backup(paths)
    output(translate("installer.current_associations"))
    for mime_type in URL_SCHEME_MIME_TYPES:
        output(f"  {mime_type}: {describe_handler(current_handlers[mime_type])}")
    output(f"  {translate('installer.kde_browser')}: {describe_handler(current_handlers[KDE_BROWSER_KEY])}")
    output(translate("installer.will_change", desktop_file=DESKTOP_FILE_NAME))

    if not confirm(translate("installer.confirm_install")):
        output(translate("installer.install_cancelled"))
        return 1

    preferred_desktop_files = [
        *(current_handlers[mime_type] for mime_type in URL_SCHEME_MIME_TYPES),
        *(previous_backup.get(mime_type, "") for mime_type in URL_SCHEME_MIME_TYPES),
    ]
    config, config_changed = prepare_config(paths, installed, preferred_desktop_files, output, ask, reconfigure)

    write_backup(paths, merge_backup(previous_backup, current_handlers))
    copy_package(source_package_dir, paths)
    write_launcher(paths, python_executable)
    write_desktop_entry(paths, config.browser_spec.icon_name if config else GENERIC_BROWSER_ICON)
    output(translate("installer.files_installed", path=paths.app_dir))
    if config is not None:
        if config_changed:
            save_config(config, paths.config_file)
            output(translate("installer.config_saved", path=paths.config_file))
        describe_mapping(config, output)

    refresh_desktop_caches(paths, runner, output)
    handlers_applied = set_url_handlers(DESKTOP_FILE_NAME, runner, output)
    set_kde_browser(DESKTOP_FILE_NAME, runner, output)

    applied_handlers = query_current_handlers(runner)
    if handlers_applied and all(applied_handlers[mime] == DESKTOP_FILE_NAME for mime in URL_SCHEME_MIME_TYPES):
        output(translate("installer.done"))
        output("")
        output(translate("installer.hint_settings_button", button=translate("picker.configure")))
        output(translate("installer.hint_settings_command", command=f"{paths.launcher} --settings"))
        output(translate("installer.hint_reconfigure"))
        return 0

    output(translate("installer.registration_unconfirmed"))
    output(translate("installer.register_manually"))
    return 2


def _fallback_desktop_files(paths: InstallPaths) -> list[str]:
    try:
        config = load_config(paths.config_file)
    except ConfigError:
        config = None
    configured = list(config.browser_spec.desktop_file_names) if config else []
    known = [desktop_file for spec in KNOWN_BROWSERS for desktop_file in spec.desktop_file_names]
    return list(dict.fromkeys([*configured, *known]))


def _resolve_restore_target(backup_value: str, paths: InstallPaths, fallback_desktop_files: list[str]) -> str:
    if backup_value and backup_value != DESKTOP_FILE_NAME:
        return backup_value
    for desktop_file in fallback_desktop_files:
        for applications_dir in (paths.applications_dir, Path("/usr/share/applications"), Path("/usr/local/share/applications")):
            if (applications_dir / desktop_file).is_file():
                return desktop_file
    return ""


def _remove_path(path: Path) -> None:
    if path.is_dir() and not path.is_symlink():
        shutil.rmtree(path)
    else:
        path.unlink(missing_ok=True)


def uninstall(
    paths: InstallPaths,
    runner: CommandRunner = run_command,
    confirm: Callable[[str], bool] = lambda question: True,
    output: Callable[[str], None] = print,
    purge: bool = False,
) -> int:
    backup = load_backup(paths)
    current_handlers = query_current_handlers(runner)

    fallback_desktop_files = _fallback_desktop_files(paths)
    restore_plan = {}
    for mime_type in URL_SCHEME_MIME_TYPES:
        if current_handlers[mime_type] == DESKTOP_FILE_NAME:
            restore_plan[mime_type] = _resolve_restore_target(backup.get(mime_type, ""), paths, fallback_desktop_files)

    output(translate("installer.uninstall_will"))
    for mime_type, target in restore_plan.items():
        output(translate("installer.restore_handler", mime_type=mime_type, target=describe_handler(target)))
    if current_handlers[KDE_BROWSER_KEY] == DESKTOP_FILE_NAME:
        output(translate("installer.restore_kde_browser", target=describe_handler(backup.get(KDE_BROWSER_KEY, ""))))
    output(translate("installer.remove_files", app_dir=paths.app_dir, launcher=paths.launcher, desktop_file=paths.desktop_file))
    if purge:
        output(translate("installer.remove_config", path=paths.config_dir))

    if not confirm(translate("installer.confirm_uninstall")):
        output(translate("installer.uninstall_cancelled"))
        return 1

    targets_by_handler: dict[str, list[str]] = {}
    for mime_type, target in restore_plan.items():
        if target:
            targets_by_handler.setdefault(target, []).append(mime_type)
        else:
            output(translate("installer.no_previous_handler", mime_type=mime_type))
    for target, mime_types in targets_by_handler.items():
        _run_checked(runner, ["xdg-mime", "default", target, *mime_types], output)

    if current_handlers[KDE_BROWSER_KEY] == DESKTOP_FILE_NAME:
        set_kde_browser(backup.get(KDE_BROWSER_KEY, ""), runner, output)

    for path in (paths.desktop_file, paths.launcher, paths.app_dir, paths.state_dir):
        _remove_path(path)
    if purge:
        _remove_path(paths.config_dir)

    refresh_desktop_caches(paths, runner, output)
    output(translate("installer.uninstall_done"))
    return 0


def ask_yes_no(question: str) -> bool:
    try:
        answer = input(f"{question} {translate('prompt.yes_no_hint')} ")
    except EOFError:
        return False
    return is_yes(answer)


def ask_text(question: str, default: str) -> str:
    try:
        return input(f"{question} [{default}] ")
    except EOFError:
        return default


def apply_installer_language(paths: InstallPaths) -> None:
    try:
        config = load_config(paths.config_file)
    except ConfigError:
        config = None
    set_language(resolve_language(config.language if config else None))


def main(argv: list[str] | None = None) -> int:
    paths = InstallPaths.from_environment()
    apply_installer_language(paths)

    parser = argparse.ArgumentParser(
        prog=f"{APP_ID}-installer", description=translate("installer.description", app=translate("app.name"))
    )
    subcommands = parser.add_subparsers(dest="command", required=True)
    install_parser = subcommands.add_parser("install")
    install_parser.add_argument("--yes", action="store_true", help=translate("installer.argument_yes"))
    install_parser.add_argument("--reconfigure", action="store_true", help=translate("installer.argument_reconfigure"))
    uninstall_parser = subcommands.add_parser("uninstall")
    uninstall_parser.add_argument("--yes", action="store_true", help=translate("installer.argument_yes"))
    uninstall_parser.add_argument("--purge", action="store_true", help=translate("installer.argument_purge"))
    arguments = parser.parse_args(argv)

    confirm = (lambda question: True) if arguments.yes else ask_yes_no
    if arguments.command == "install":
        return install(
            paths,
            Path(__file__).resolve().parent,
            confirm=confirm,
            ask=None if arguments.yes else ask_text,
            reconfigure=arguments.reconfigure,
        )
    return uninstall(paths, confirm=confirm, purge=arguments.purge)


if __name__ == "__main__":
    sys.exit(main())
