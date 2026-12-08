import secrets

from fastapi import Header, HTTPException

from hw3.config import settings


async def require_internal_key(
    x_internal_key: str | None = Header(default=None),
):
    expected = settings.service_internal_key.get_secret_value()

    if not x_internal_key or not secrets.compare_digest(
        x_internal_key,
        expected,
    ):
        raise HTTPException(
            status_code=403,
            detail="Internal authorization required",
        )