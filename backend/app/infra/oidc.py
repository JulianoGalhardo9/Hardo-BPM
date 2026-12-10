"""Login corporativo por OIDC (Authlib): Google, Microsoft Entra, Okta, Keycloak e outros."""

from typing import Any

from authlib.integrations.starlette_client import OAuth

from app.config import Settings
from app.infra.usuarios import PerfilExterno

PROVEDOR = "empresa"


def criar_oauth(settings: Settings) -> OAuth:
    oauth = OAuth()
    if settings.oidc_configurado:
        assert settings.oidc_issuer and settings.oidc_client_secret
        oauth.register(
            name=PROVEDOR,
            client_id=settings.oidc_client_id,
            client_secret=settings.oidc_client_secret.get_secret_value(),
            server_metadata_url=f"{settings.oidc_issuer.rstrip('/')}/.well-known/openid-configuration",
            client_kwargs={"scope": settings.oidc_escopos},
        )
    return oauth


def perfil_do_token(claims: dict[str, Any]) -> PerfilExterno:
    """Converte as claims do id_token/userinfo em perfil (grupos, se o provedor mandar)."""
    login = str(claims.get("preferred_username") or claims.get("email") or claims["sub"])
    nome = str(claims.get("name") or login)
    email = claims.get("email")
    grupos = claims.get("groups") or claims.get("roles") or []
    return PerfilExterno(
        login=login.lower(),
        nome=nome,
        email=str(email) if email else None,
        grupos=tuple(str(g) for g in grupos),
    )
