"""Explicit, local operator commands for OWOW."""

__all__ = ["OperatorService"]


def __getattr__(name: str):
    if name == "OperatorService":
        from .service import OperatorService

        return OperatorService
    raise AttributeError(name)
