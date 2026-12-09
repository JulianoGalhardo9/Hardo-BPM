"""Login pelo Okta (OIDC) e, só em desenvolvimento, login simulado."""

from typing import Any

from authlib.integrations.starlette_client import OAuthError
from fastapi import APIRouter, HTTPException, Request, status
from fastapi.responses import RedirectResponse
from pydantic import BaseModel, Field

from app.api.deps import (
    RepoUsuariosDep,
    SettingsDep,
    UsuarioDep,
    UsuarioLogado,
    ambiente_exibido,
    iniciar_sessao,
    registrar_saida,
)
from app.config import Ambiente
from app.infra.okta import perfil_do_token
from app.infra.usuarios import PerfilExterno

router = APIRouter(tags=["autenticação"])


class ConfigLogin(BaseModel):
    okta: bool
    dev_login: bool
    # dev, hml ou prod como a tela deve mostrar: a faixa aparece fora de produção
    ambiente: str = "prod"
    # só em desenvolvimento: o admin pode ver o sistema como em produção (sem a faixa)
    pode_trocar_modo: bool = False


@router.get("/auth/config")
def config_login(request: Request, settings: SettingsDep) -> ConfigLogin:
    return ConfigLogin(
        okta=settings.okta_configurado,
        dev_login=settings.dev_login_ativo,
        ambiente=ambiente_exibido(request, settings),
        pode_trocar_modo=settings.ambiente == Ambiente.DESENVOLVIMENTO,
    )


@router.get("/auth/login")
async def login(request: Request, settings: SettingsDep) -> Any:
    if not settings.okta_configurado:
        raise HTTPException(status.HTTP_503_SERVICE_UNAVAILABLE, "Okta não configurado")
    destino = str(request.url_for("callback"))
    return await request.app.state.oauth.okta.authorize_redirect(request, destino)


@router.get("/auth/callback", name="callback")
async def callback(request: Request, repo: RepoUsuariosDep, settings: SettingsDep) -> Any:
    try:
        token = await request.app.state.oauth.okta.authorize_access_token(request)
    except OAuthError as erro:
        raise HTTPException(status.HTTP_401_UNAUTHORIZED, f"Login recusado: {erro.error}") from erro
    claims = dict(token.get("userinfo") or {})
    iniciar_sessao(request, perfil_do_token(claims), repo, settings)
    return RedirectResponse("/", status_code=status.HTTP_303_SEE_OTHER)


@router.post("/auth/logout")
def logout(request: Request, settings: SettingsDep) -> dict[str, bool]:
    registrar_saida(request, "Okta" if settings.okta_configurado else "Login de desenvolvimento")
    request.session.clear()
    return {"ok": True}


class DevLogin(BaseModel):
    login: str = Field(min_length=1, max_length=200)


def _nome_do_login(login: str) -> str:
    """'ana.silva@empresa.com' -> 'Ana Silva'"""
    partes = login.split("@")[0].replace("_", ".").replace("-", ".").split(".")
    return " ".join(p.capitalize() for p in partes if p) or login


@router.post("/auth/dev-login")
def dev_login(
    dados: DevLogin, request: Request, repo: RepoUsuariosDep, settings: SettingsDep
) -> UsuarioLogado:
    if not settings.dev_login_ativo:
        raise HTTPException(status.HTTP_404_NOT_FOUND)
    login = dados.login.strip().lower()
    admins = {a.strip().lower() for a in settings.dev_login_admins}
    grupos = (settings.grupo_dev,) if login in admins else ()
    perfil = PerfilExterno(login=login, nome=_nome_do_login(login), email=None, grupos=grupos)
    return iniciar_sessao(request, perfil, repo, settings, origem="Login de desenvolvimento")


@router.get("/api/me")
def me(usuario: UsuarioDep) -> UsuarioLogado:
    return usuario
