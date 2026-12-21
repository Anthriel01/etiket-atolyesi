class AppError(Exception):
    """Base for errors shown to the user. The message is Turkish and safe to display."""


class NotFound(AppError):
    pass


class InvalidInput(AppError):
    pass


class Conflict(AppError):
    """The data changed since the caller last saw it."""


class SourceConflict(Conflict):
    """A source file no longer holds the text an edit was based on. Nothing was written."""

    def __init__(self, keys: list[str]):
        self.keys = keys
        super().__init__(
            f"Dosya dışarıdan değişmiş: {len(keys)} kayıtta eski metin uyuşmuyor. Hiçbir şey yazılmadı."
        )


class FileBusy(AppError):
    """Windows kept the file locked by another program."""
