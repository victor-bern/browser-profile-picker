from dataclasses import dataclass


@dataclass(frozen=True)
class PickerResult:
    role: str | None
    configure_requested: bool = False
