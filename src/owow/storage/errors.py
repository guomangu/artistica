"""Errors raised by the local project metadata store."""


class StorageError(Exception):
    """Base class for project storage failures."""


class InvalidRecordError(StorageError, ValueError):
    """A mapping is incompatible with the versioned project schemas."""


class ProjectNotInitializedError(StorageError):
    """The project manifest has not been initialized."""


class ProjectAlreadyInitializedError(StorageError):
    """A new-project initialization found pre-existing OWOW state."""


class ArtifactConflictError(StorageError):
    """An artifact ID or URI already names different immutable content."""


class ProtectedArtifactError(StorageError):
    """An operation attempted to replace or unlock a human-owned artifact."""


class ArtifactIntegrityError(StorageError):
    """A supplied content hash or size does not match the local file."""


class ArtifactChangedError(StorageError):
    """A registered file changed after it was recorded; derived runs are stale."""


class UnknownArtifactError(StorageError, KeyError):
    """A referenced artifact does not exist in this project registry."""


class UnknownRunError(StorageError, KeyError):
    """A referenced transform run does not exist in this project registry."""


class UnknownCheckpointError(StorageError, KeyError):
    """A referenced checkpoint does not exist in this project registry."""


class InvalidRunTransitionError(StorageError):
    """A run status transition is not permitted."""
