"""One error type for everything a person needs to be told. Messages never hold email text, keys or tokens."""


class AppError(Exception):
    def __init__(self, kind: str, message: str, status: int = 400, **details):
        super().__init__(message)
        self.kind, self.message, self.status, self.details = kind, message, status, details
