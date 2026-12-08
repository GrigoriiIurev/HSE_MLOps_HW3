from secrets import compare_digest

from fastapi import Depends, HTTPException
from fastapi.security import HTTPBearer, HTTPAuthorizationCredentials

from hw3.config import settings
from hw3.database import SessionLocal
from hw3.service.models import Identity


security = HTTPBearer(auto_error=False)

TOKENS = {
    "alice": settings.token_alice,
    "anton": settings.token_anton,
    "olga": settings.token_olga,
    "boris": settings.token_boris,
}


async def get_current_user(
    credentials: HTTPAuthorizationCredentials | None = Depends(security),
) -> Identity:

    if credentials is None:
        raise HTTPException(status_code=401, detail="Unauthorized")

    user_id = None

    for name, token in TOKENS.items():
        if compare_digest(credentials.credentials, token):
            user_id = name
            break

    if user_id is None:
        raise HTTPException(status_code=401, detail="Invalid token")

    async with SessionLocal() as session:
        user = await session.get(Identity, user_id)

    if user is None:
        raise HTTPException(status_code=401, detail="Unknown user")

    return user