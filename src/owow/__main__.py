"""Entry point for ``python -m owow``; importing the package remains inert."""

from .operator.cli import main


if __name__ == "__main__":
    raise SystemExit(main())
