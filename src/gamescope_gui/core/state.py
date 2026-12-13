"""Form state: the options the user set, plus unknown flags and other launch options."""

from __future__ import annotations

from dataclasses import dataclass, field
from typing import Any


@dataclass(frozen=True)
class Monitor:
    width: int
    height: int
    refresh: int


@dataclass
class State:
    values: dict[str, Any] = field(default_factory=dict)
    extra_flags: dict[str, str] = field(default_factory=dict)
    other_launch_options: str = ""

    def to_dict(self) -> dict[str, Any]:
        return {
            "values": dict(self.values),
            "extra_flags": dict(self.extra_flags),
            "other_launch_options": self.other_launch_options,
        }

    @classmethod
    def from_dict(cls, data: dict[str, Any]) -> State:
        """Raises ValueError if `data` does not have the shape `to_dict` produces.

        ValueError (not TypeError) because callers treat it like any corrupt profile."""
        if not isinstance(data, dict):
            msg = f"saved state must be an object, not {type(data).__name__}"
            raise ValueError(msg)  # noqa: TRY004
        values = data.get("values", {})
        extra_flags = data.get("extra_flags", {})
        for key, item in (("values", values), ("extra_flags", extra_flags)):
            if not isinstance(item, dict):
                msg = f"saved state field {key!r} must be an object, not {type(item).__name__}"
                raise ValueError(msg)  # noqa: TRY004
        return cls(
            values=dict(values),
            extra_flags={str(k): str(v) for k, v in extra_flags.items()},
            other_launch_options=str(data.get("other_launch_options", "")),
        )
