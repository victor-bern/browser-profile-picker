import importlib
import os
import string
import sys

SUPPORTED_LANGUAGES = ("en", "pt", "es", "ja", "zh", "ko", "ru")
LANGUAGE_NAMES = {
    "en": "English",
    "pt": "Português (Brasil)",
    "es": "Español",
    "ja": "日本語",
    "zh": "简体中文",
    "ko": "한국어",
    "ru": "Русский",
}
DESKTOP_LOCALE_CODES = {
    "pt": ("pt_BR", "pt"),
    "es": ("es",),
    "ja": ("ja",),
    "zh": ("zh_CN",),
    "ko": ("ko",),
    "ru": ("ru",),
}
FALLBACK_LANGUAGE = "en"
AUTO_LANGUAGE = "auto"
LOCALE_ENVIRONMENT_VARIABLES = ("LC_ALL", "LC_MESSAGES", "LANG")

_current_language: str | None = None
_catalogs: dict[str, dict[str, str]] = {}


def normalize_language(value: str | None) -> str | None:
    if not value:
        return None
    base = value.split(".")[0].split("@")[0].replace("-", "_").split("_")[0].lower()
    return base if base in SUPPORTED_LANGUAGES else None


def detect_language(environment: dict[str, str] | None = None) -> str:
    environment = os.environ if environment is None else environment
    candidates = [*environment.get("LANGUAGE", "").split(":")]
    candidates += [environment.get(name, "") for name in LOCALE_ENVIRONMENT_VARIABLES]
    for candidate in candidates:
        language = normalize_language(candidate)
        if language:
            return language
    return FALLBACK_LANGUAGE


def resolve_language(preference: str | None, environment: dict[str, str] | None = None) -> str:
    if preference in SUPPORTED_LANGUAGES:
        return preference
    return detect_language(environment)


def set_language(language: str) -> None:
    global _current_language
    _current_language = language if language in SUPPORTED_LANGUAGES else FALLBACK_LANGUAGE


def current_language() -> str:
    if _current_language is None:
        set_language(detect_language())
    return _current_language


def catalog(language: str) -> dict[str, str]:
    if language not in _catalogs:
        module = importlib.import_module(f"edge_profile_picker.locales.{language}")
        _catalogs[language] = module.MESSAGES
    return _catalogs[language]


def translate(key: str, language: str | None = None, **values: object) -> str:
    template = catalog(language or current_language()).get(key)
    if template is None:
        template = catalog(FALLBACK_LANGUAGE)[key]
    return template.format(**values) if values else template


def placeholders(template: str) -> set[str]:
    return {field for _, field, _, _ in string.Formatter().parse(template) if field}


def yes_words(language: str | None = None) -> set[str]:
    return {word.strip().lower() for word in translate("prompt.yes_words", language).split("|") if word.strip()}


def is_yes(answer: str, language: str | None = None) -> bool:
    return answer.strip().lower() in yes_words(language)


def configured_language_preference() -> str | None:
    from edge_profile_picker.config_manager import ConfigError, load_config

    try:
        config = load_config()
    except ConfigError:
        return None
    return config.language if config else None


def command_line(arguments: list[str]) -> int:
    set_language(resolve_language(configured_language_preference()))
    if arguments[:1] == ["--is-yes"]:
        return 0 if is_yes(" ".join(arguments[1:])) else 1
    if not arguments:
        print(current_language())
        return 0
    values = dict(argument.split("=", 1) for argument in arguments[1:] if "=" in argument)
    print(translate(arguments[0], **values))
    return 0


if __name__ == "__main__":
    sys.exit(command_line(sys.argv[1:]))
