from fastapi import Depends, HTTPException, Request, status
from fastapi.security import HTTPAuthorizationCredentials, HTTPBearer
from jose import JWTError, jwt

from backend.app.core.config import settings

bearer_scheme = HTTPBearer(auto_error=True)


async def require_admin(
    request: Request,
    credentials: HTTPAuthorizationCredentials = Depends(bearer_scheme),
):
    try:
        payload = jwt.decode(credentials.credentials, settings.JWT_SECRET, algorithms=[settings.JWT_ALGORITHM])
        role = payload.get("role")

        if role == "admin":
            if payload.get("sub") != settings.ADMIN_USERNAME:
                raise JWTError()
            return payload

        if role == "group_owner":
            allowed = {int(chat_id) for chat_id in payload.get("allowed_chat_ids", [])}
            path_chat_id = request.path_params.get("chat_id")
            if path_chat_id is not None and int(path_chat_id) not in allowed:
                raise HTTPException(status.HTTP_403_FORBIDDEN, "دسترسی به این گروه ندارید")
            return payload

        raise JWTError()
    except (JWTError, ValueError, TypeError):
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="توکن معتبر نیست یا منقضی شده است",
        )
