"""Compatibility types shared by supported Python versions."""
from enum import Enum


class StringEnum(str, Enum):
    """String-valued enum with stable string formatting on Python 3.10+."""

    def __str__(self) -> str:
        return self.value
