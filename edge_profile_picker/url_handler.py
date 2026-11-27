from dataclasses import dataclass
from urllib.parse import urlsplit

ALLOWED_SCHEMES = frozenset({"http", "https"})
MAX_URL_LENGTH = 32 * 1024


class InvalidUrlError(ValueError):
    pass


@dataclass(frozen=True)
class TargetUrl:
    url: str
    host: str
    display_host: str


def _has_control_characters(text: str) -> bool:
    return any(ord(character) < 0x20 or ord(character) == 0x7F for character in text)


def _decode_idna_host(host: str) -> str:
    decoded_labels = []
    for label in host.split("."):
        if label.startswith("xn--"):
            try:
                decoded_labels.append(label.encode("ascii").decode("idna"))
                continue
            except UnicodeError:
                pass
        decoded_labels.append(label)
    return ".".join(decoded_labels)


def parse_target_url(raw_url: str) -> TargetUrl:
    candidate = raw_url.strip()
    if not candidate:
        raise InvalidUrlError("Nenhum endereço foi informado.")
    if len(candidate) > MAX_URL_LENGTH:
        raise InvalidUrlError("O endereço é longo demais.")
    if _has_control_characters(candidate):
        raise InvalidUrlError("O endereço contém caracteres de controle.")

    candidate = candidate.replace(" ", "%20")
    parts = urlsplit(candidate)

    if parts.scheme.lower() not in ALLOWED_SCHEMES:
        raise InvalidUrlError("Somente endereços http:// e https:// são aceitos.")

    try:
        host = parts.hostname
        parts.port
    except ValueError as error:
        raise InvalidUrlError("O endereço tem um host ou porta inválidos.") from error

    if not host:
        raise InvalidUrlError("O endereço não tem um host.")

    return TargetUrl(url=candidate, host=host, display_host=_decode_idna_host(host))
