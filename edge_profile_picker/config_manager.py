import json
import os
import tempfile
import tomllib
from dataclasses import dataclass, field
from pathlib import Path

from edge_profile_picker import APP_ID
from edge_profile_picker.browsers import (
    DEFAULT_BROWSER_ID,
    BrowserSpec,
    browser_spec,
    browser_spec_or_default,
    user_data_dir_for,
)
from edge_profile_picker.i18n import AUTO_LANGUAGE, SUPPORTED_LANGUAGES, translate
from edge_profile_picker.profile_manager import BrowserProfile

ROLE_PERSONAL = "personal"
ROLE_WORK = "work"
ROLES = (ROLE_PERSONAL, ROLE_WORK)

CANCEL_DO_NOTHING = "nothing"
CANCEL_ACTIONS = (CANCEL_DO_NOTHING, ROLE_PERSONAL, ROLE_WORK)

CONFIG_FILE_NAME = "config.toml"

PERSONAL_EMAIL_PROVIDERS = frozenset(
    {
        "gmail",
        "googlemail",
        "hotmail",
        "outlook",
        "live",
        "msn",
        "yahoo",
        "ymail",
        "icloud",
        "me",
        "mac",
        "proton",
        "protonmail",
        "pm",
        "bol",
        "uol",
        "terra",
        "ig",
        "aol",
        "gmx",
        "zoho",
        "tutanota",
        "yandex",
        "mail",
        "inbox",
        "bk",
        "list",
        "rambler",
        "qq",
        "foxmail",
        "163",
        "126",
        "yeah",
        "sina",
        "sohu",
        "aliyun",
        "naver",
        "daum",
        "hanmail",
        "kakao",
        "docomo",
        "ezweb",
        "softbank",
        "nifty",
    }
)


class ConfigError(Exception):
    pass


@dataclass
class ProfileSlot:
    label: str
    directory: str


def default_role_label(role: str) -> str:
    return translate(f"role.{role}")


def is_default_role_label(role: str, label: str) -> bool:
    stripped = label.strip()
    return not stripped or stripped in {translate(f"role.{role}", language) for language in SUPPORTED_LANGUAGES}


def normalize_role_label(role: str, label: object) -> str:
    if not isinstance(label, str) or is_default_role_label(role, label):
        return ""
    return label.strip()


def default_user_data_dir_string() -> str:
    return str(user_data_dir_for(browser_spec_or_default(DEFAULT_BROWSER_ID)))


@dataclass
class Config:
    browser: str = DEFAULT_BROWSER_ID
    browser_executable: str = ""
    user_data_dir: str = field(default_factory=default_user_data_dir_string)
    on_cancel: str = CANCEL_DO_NOTHING
    remember_domains: bool = False
    open_in_only_open_profile: bool = False
    language: str = AUTO_LANGUAGE
    profiles: dict[str, ProfileSlot] = field(default_factory=dict)

    @property
    def browser_spec(self) -> BrowserSpec:
        return browser_spec_or_default(self.browser)

    @property
    def user_data_path(self) -> Path:
        return Path(self.user_data_dir).expanduser()

    def slot(self, role: str) -> ProfileSlot:
        return self.profiles[role]

    def display_label(self, role: str) -> str:
        slot = self.profiles.get(role)
        return slot.label if slot and slot.label else default_role_label(role)


def config_path(environment: dict[str, str] | None = None) -> Path:
    environment = os.environ if environment is None else environment
    config_home = environment.get("XDG_CONFIG_HOME") or str(Path.home() / ".config")
    return Path(config_home) / APP_ID / CONFIG_FILE_NAME


def is_personal_email(email: str) -> bool:
    domain = email.rpartition("@")[2].lower()
    return domain.split(".")[0] in PERSONAL_EMAIL_PROVIDERS


def order_profiles_personal_first(profiles: list[BrowserProfile]) -> list[BrowserProfile]:
    personal = [profile for profile in profiles if profile.email and is_personal_email(profile.email)]
    corporate = [profile for profile in profiles if profile.email and not is_personal_email(profile.email)]
    if personal and corporate:
        remaining = [profile for profile in profiles if profile not in personal and profile not in corporate]
        return [personal[0], corporate[0], *personal[1:], *corporate[1:], *remaining]
    return list(profiles)


def build_initial_config(
    profiles: list[BrowserProfile],
    browser_id: str,
    browser_executable: str,
    user_data_dir: Path,
) -> Config:
    directories = [profile.directory for profile in order_profiles_personal_first(profiles)]
    personal_directory = directories[0] if directories else "Default"
    work_directory = directories[1] if len(directories) > 1 else "Profile 1"
    return Config(
        browser=browser_id,
        browser_executable=browser_executable,
        user_data_dir=str(user_data_dir),
        profiles={
            ROLE_PERSONAL: ProfileSlot("", personal_directory),
            ROLE_WORK: ProfileSlot("", work_directory),
        },
    )


def _require_string(table: dict, key: str, context: str) -> str:
    value = table.get(key)
    if not isinstance(value, str) or not value.strip():
        raise ConfigError(translate("config.field_invalid", field=f"{context}.{key}"))
    return value


def parse_config(data: dict) -> Config:
    profiles_table = data.get("profiles")
    if not isinstance(profiles_table, dict):
        raise ConfigError(translate("config.section_missing", section="profiles"))

    profiles = {}
    for role in ROLES:
        slot_table = profiles_table.get(role)
        if not isinstance(slot_table, dict):
            raise ConfigError(translate("config.section_missing", section=f"profiles.{role}"))
        profiles[role] = ProfileSlot(
            label=normalize_role_label(role, slot_table.get("label")),
            directory=_require_string(slot_table, "directory", f"profiles.{role}"),
        )

    browser_id = data.get("browser", DEFAULT_BROWSER_ID)
    if not isinstance(browser_id, str) or browser_spec(browser_id) is None:
        browser_id = DEFAULT_BROWSER_ID
    browser_executable = data.get("browser_executable", data.get("edge_executable", ""))
    user_data_dir = data.get("user_data_dir") or str(user_data_dir_for(browser_spec_or_default(browser_id)))
    on_cancel = data.get("on_cancel", CANCEL_DO_NOTHING)
    remember_domains = data.get("remember_domains", False)
    open_in_only_open_profile = data.get("open_in_only_open_profile", False)
    language = data.get("language", AUTO_LANGUAGE)

    return Config(
        browser=browser_id,
        browser_executable=browser_executable if isinstance(browser_executable, str) else "",
        user_data_dir=user_data_dir if isinstance(user_data_dir, str) else default_user_data_dir_string(),
        on_cancel=on_cancel if on_cancel in CANCEL_ACTIONS else CANCEL_DO_NOTHING,
        remember_domains=remember_domains if isinstance(remember_domains, bool) else False,
        open_in_only_open_profile=open_in_only_open_profile if isinstance(open_in_only_open_profile, bool) else False,
        language=language if language in SUPPORTED_LANGUAGES else AUTO_LANGUAGE,
        profiles=profiles,
    )


def load_config(path: Path | None = None) -> Config | None:
    path = config_path() if path is None else path
    try:
        raw = path.read_bytes()
    except FileNotFoundError:
        return None
    except OSError as error:
        raise ConfigError(translate("config.read_failed", path=path, error=error)) from error

    try:
        data = tomllib.loads(raw.decode("utf-8"))
    except (UnicodeDecodeError, tomllib.TOMLDecodeError) as error:
        raise ConfigError(translate("config.file_invalid", path=path, error=error)) from error

    return parse_config(data)


def _toml_string(value: str) -> str:
    return json.dumps(value, ensure_ascii=False)


def _toml_bool(value: bool) -> str:
    return "true" if value else "false"


def serialize_config(config: Config) -> str:
    lines = [
        f"browser = {_toml_string(config.browser)}",
        f"browser_executable = {_toml_string(config.browser_executable)}",
        f"user_data_dir = {_toml_string(config.user_data_dir)}",
        f"on_cancel = {_toml_string(config.on_cancel)}",
        f"remember_domains = {_toml_bool(config.remember_domains)}",
        f"open_in_only_open_profile = {_toml_bool(config.open_in_only_open_profile)}",
        f"language = {_toml_string(config.language)}",
    ]
    for role in ROLES:
        slot = config.profiles[role]
        lines += [
            "",
            f"[profiles.{role}]",
            f"label = {_toml_string(slot.label)}",
            f"directory = {_toml_string(slot.directory)}",
        ]
    return "\n".join(lines) + "\n"


def save_config(config: Config, path: Path | None = None) -> Path:
    path = config_path() if path is None else path
    path.parent.mkdir(parents=True, exist_ok=True)
    file_descriptor, temporary_name = tempfile.mkstemp(dir=path.parent, prefix=".config-", suffix=".toml")
    try:
        with os.fdopen(file_descriptor, "w", encoding="utf-8") as temporary_file:
            temporary_file.write(serialize_config(config))
        os.replace(temporary_name, path)
    except BaseException:
        Path(temporary_name).unlink(missing_ok=True)
        raise
    return path
