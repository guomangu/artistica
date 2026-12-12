"""Optional FFmpeg reference adapter.

Importing this package does not locate or execute FFmpeg. The system tools are
resolved only when a handler is called after explicit plugin activation.
"""

from .plugin import handlers

__all__ = ["handlers"]
