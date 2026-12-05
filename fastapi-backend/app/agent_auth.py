from dataclasses import dataclass

import jwt
from fastapi import Depends, HTTPException, status
from fastapi.security import HTTPAuthorizationCredentials, HTTPBearer
from jwt import PyJWKClient
from jwt.exceptions import PyJWTError

from .config import settings


bearer_scheme = HTTPBearer(auto_error=False)


@dataclass(frozen=True)
class AgentIdentity:
    object_id: str
    display_name: str | None
    username: str | None


def _authentication_settings() -> tuple[str, str, str]:
    tenant_id = settings.entra_tenant_id
    client_id = settings.entra_api_client_id
    audience = settings.entra_audience or client_id
    if not tenant_id or not client_id or not audience:
        raise HTTPException(
            status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
            detail="Microsoft Entra authentication is not configured for the agent API.",
        )
    return tenant_id, client_id, audience


def require_agent_identity(
    credentials: HTTPAuthorizationCredentials | None = Depends(bearer_scheme),
) -> AgentIdentity:
    tenant_id, _, audience = _authentication_settings()
    if credentials is None or credentials.scheme.lower() != "bearer":
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="A Microsoft Entra bearer token is required.",
            headers={"WWW-Authenticate": "Bearer"},
        )

    issuer = f"https://login.microsoftonline.com/{tenant_id}/v2.0"
    jwks_client = PyJWKClient(
        f"https://login.microsoftonline.com/{tenant_id}/discovery/v2.0/keys",
        cache_jwk_set=True,
        lifespan=3600,
    )
    try:
        signing_key = jwks_client.get_signing_key_from_jwt(credentials.credentials)
        claims = jwt.decode(
            credentials.credentials,
            signing_key.key,
            algorithms=["RS256"],
            audience=audience,
            issuer=issuer,
            options={"require": ["exp", "iat", "iss", "aud", "oid"]},
        )
    except PyJWTError as error:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="The Microsoft Entra access token is invalid or expired.",
            headers={"WWW-Authenticate": "Bearer"},
        ) from error

    scopes = set(str(claims.get("scp", "")).split())
    if settings.entra_required_scope not in scopes:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail=f"The access token is missing the {settings.entra_required_scope} scope.",
        )

    return AgentIdentity(
        object_id=str(claims["oid"]),
        display_name=claims.get("name"),
        username=claims.get("preferred_username"),
    )
