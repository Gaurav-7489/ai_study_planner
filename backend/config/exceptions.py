"""Uniform error envelope.

Every error response contains ``detail`` (a human readable summary). Validation
errors additionally contain ``errors`` keyed by field so clients can show
actionable messages next to the right input.
"""
from django.core.exceptions import ValidationError as DjangoValidationError
from rest_framework import status
from rest_framework.exceptions import ValidationError
from rest_framework.response import Response
from rest_framework.views import exception_handler


def api_exception_handler(exc, context):
    if isinstance(exc, DjangoValidationError):
        exc = ValidationError(exc.message_dict if hasattr(exc, "error_dict") else exc.messages)
    response = exception_handler(exc, context)
    if response is None:
        return None
    data = response.data
    if isinstance(exc, ValidationError):
        errors = data if isinstance(data, dict) else {"non_field_errors": data}
        flat = []
        for field, msgs in errors.items():
            msgs = msgs if isinstance(msgs, (list, tuple)) else [msgs]
            flat.append(f"{field}: {' '.join(str(m) for m in msgs)}" if field != "non_field_errors" else " ".join(str(m) for m in msgs))
        response.data = {"detail": "Validation failed. " + " | ".join(flat), "errors": errors}
        response.status_code = status.HTTP_400_BAD_REQUEST
    elif isinstance(data, dict) and "detail" in data:
        response.data = {"detail": str(data["detail"])}
        if "code" in data:
            response.data["code"] = data["code"]
    return response
