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
        return cls(
            values=dict(data.get("values", {})),
            extra_flags={str(k): str(v) for k, v in data.get("extra_flags", {}).items()},
            other_launch_options=str(data.get("other_launch_options", "")),
        )
