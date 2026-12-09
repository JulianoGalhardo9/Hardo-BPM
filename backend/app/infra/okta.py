"""Cliente OIDC do Okta (Authlib)."""

from typing import Any

from authlib.integrations.starlette_client import OAuth

from app.config import Settings
from app.infra.usuarios import PerfilExterno


def criar_oauth(settings: Settings) -> OAuth:
    oauth = OAuth()
    if settings.okta_configurado:
        assert settings.okta_issuer and settings.okta_client_secret
        oauth.register(
            name="okta",
            client_id=settings.okta_client_id,
            client_secret=settings.okta_client_secret.get_secret_value(),
            server_metadata_url=f"{settings.okta_issuer.rstrip('/')}/.well-known/openid-configuration",
            # "groups" precisa estar liberado no app do Okta (claim de grupos do AD)
            client_kwargs={"scope": "openid profile email groups"},
        )
    return oauth


def perfil_do_token(claims: dict[str, Any]) -> PerfilExterno:
    """Converte as claims do id_token/userinfo do Okta em perfil."""
    login = str(claims.get("preferred_username") or claims.get("email") or claims["sub"])
    nome = str(claims.get("name") or login)
    email = claims.get("email")
    grupos = claims.get("groups") or []
    return PerfilExterno(
        login=login.lower(),
        nome=nome,
        email=str(email) if email else None,
        grupos=tuple(str(g) for g in grupos),
    )
