# 📪 Dibuat oleh Mark (github.com/Mark2415)
"""Errors whose message is safe to show to the user."""


class AgendaError(Exception):
    """A rule of the app was broken; the message explains which one."""


class DatabaseUnavailable(AgendaError):
    """The online database cannot be reached or refuses us; the message says what to do."""


class PermissionDenied(AgendaError):
    def __init__(self, message: str = "Akses ditolak."):
        super().__init__(message)
