"""Optional standard-library glTF mesh adapter.

Importing this package defines handlers only. It does not read artifacts,
create files, discover external tools, or render a scene.
"""

from .plugin import handlers

__all__ = ["handlers"]
