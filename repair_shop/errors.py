class WorkshopError(Exception):
    """Ожидаемая ошибка предметной области."""


class ValidationError(WorkshopError):
    pass


class NotFoundError(WorkshopError):
    pass


class PermissionDenied(WorkshopError):
    pass


class ConflictError(WorkshopError):
    pass
