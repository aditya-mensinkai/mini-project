"""
Custom exceptions and error response models for the API.
"""

from fastapi import HTTPException, status
from pydantic import BaseModel


class ErrorDetail(BaseModel):
    code: str
    message: str
    detail: str | None = None


class ErrorResponse(BaseModel):
    error: ErrorDetail


class APIException(Exception):
    """Base exception for API errors."""

    def __init__(self, code: str, message: str, detail: str | None = None, status_code: int = 500):
        self.code = code
        self.message = message
        self.detail = detail
        self.status_code = status_code
        super().__init__(message)


class CheckpointNotFoundError(APIException):
    def __init__(self, checkpoint_name: str):
        super().__init__(
            code="checkpoint_not_found",
            message=f"{checkpoint_name} checkpoint not loaded. Run training or upload checkpoint.",
            status_code=status.HTTP_409_CONFLICT,
        )


class ModelMismatchError(APIException):
    def __init__(self, configured: str, checkpoint: str):
        super().__init__(
            code="model_mismatch",
            message=f"Config model '{configured}' does not match checkpoint '{checkpoint}'",
            detail="Reconfigure or retrain the model.",
            status_code=status.HTTP_409_CONFLICT,
        )


class InvalidInputError(APIException):
    def __init__(self, message: str):
        super().__init__(
            code="invalid_input",
            message=message,
            status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
        )


class NotFoundError(APIException):
    def __init__(self, resource: str, identifier: str):
        super().__init__(
            code="not_found",
            message=f"{resource} '{identifier}' not found",
            status_code=status.HTTP_404_NOT_FOUND,
        )


class UploadError(APIException):
    def __init__(self, message: str):
        super().__init__(
            code="upload_error",
            message=message,
            status_code=status.HTTP_413_REQUEST_ENTITY_TOO_LARGE,
        )


class ServiceBusyError(APIException):
    def __init__(self, reason: str = "Service is busy with another operation"):
        super().__init__(
            code="service_busy",
            message=reason,
            detail="Try again in a few moments.",
            status_code=status.HTTP_409_CONFLICT,
        )


def api_exception_handler(request, exc: APIException):
    """Convert APIException to FastAPI HTTPException."""
    return ErrorResponse(error=ErrorDetail(code=exc.code, message=exc.message, detail=exc.detail))
