"""Login: e-mail e senha do próprio sistema, login corporativo (OIDC) e, só em desenvolvimento,
o login simulado. Numa instalação nova, a tela cria o primeiro admin."""

import hmac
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
    _ip,
    abrir_sessao,
    ambiente_exibido,
    get_log_acessos,
    gravar_sessao,
    iniciar_sessao,
    registrar_saida,
    usuario_da_sessao,
)
from app.config import Ambiente, Settings
from app.infra.acessos import Acesso, Resultado
from app.infra.oidc import PROVEDOR, perfil_do_token
from app.infra.senhas import SenhaFraca, Tentativas, confere, conferir_forca, gerar_resumo
from app.infra.usuarios import PerfilExterno, RegraUsuarioViolada

router = APIRouter(tags=["autenticação"])

ORIGEM_SENHA = "Senha"
# o login de teste (sem senha) só vale para quem está no próprio computador da API
_LOCAIS = {"127.0.0.1", "::1", "localhost", "testclient"}


def dev_login_liberado(request: Request, settings: Settings) -> bool:
    return settings.dev_login_ativo and (request.client is None or request.client.host in _LOCAIS)


def codigo_instalacao(request: Request) -> str | None:
    """Código que só aparece no terminal da API: sem ele, quem chegasse primeiro à tela de
    instalação viraria admin."""
    return getattr(request.app.state, "codigo_instalacao", None)


ORIGEM_OIDC = "Login corporativo"
_tentativas = Tentativas()
_RESUMO_FALSO = gerar_resumo("senha-que-ninguem-tem-123")


class ConfigLogin(BaseModel):
    senha: bool  # login com e-mail e senha
    oidc: bool  # login corporativo configurado
    oidc_nome: str = ""  # texto do botão
    dev_login: bool
    # instalação nova, sem nenhum admin: a tela pede para criar o primeiro
    precisa_instalar: bool = False
    # dev, hml ou prod como a tela deve mostrar: a faixa aparece fora de produção
    ambiente: str = "prod"
    # só em desenvolvimento: o admin pode ver o sistema como em produção (sem a faixa)
    pode_trocar_modo: bool = False


@router.get("/auth/config")
def config_login(request: Request, settings: SettingsDep, repo: RepoUsuariosDep) -> ConfigLogin:
    return ConfigLogin(
        senha=settings.login_senha,
        oidc=settings.oidc_configurado,
        oidc_nome=settings.oidc_nome if settings.oidc_configurado else "",
        dev_login=dev_login_liberado(request, settings),
        precisa_instalar=settings.login_senha
        and not settings.dev_login_ativo
        and not repo.tem_admin(settings.grupo_dev),
        ambiente=ambiente_exibido(request, settings),
        pode_trocar_modo=settings.ambiente == Ambiente.DESENVOLVIMENTO,
    )


# ---------- e-mail e senha ----------


class Credenciais(BaseModel):
    usuario: str = Field(min_length=1, max_length=320)  # login ou e-mail
    senha: str = Field(min_length=1, max_length=200)


@router.post("/auth/login")
def login_senha(
    dados: Credenciais, request: Request, repo: RepoUsuariosDep, settings: SettingsDep
) -> UsuarioLogado:
    if not settings.login_senha:
        raise HTTPException(status.HTTP_404_NOT_FOUND)
    quem = dados.usuario.strip().lower()
    # trava por usuário e endereço: errar de propósito de outro lugar não bloqueia a pessoa
    chave = f"{quem}|{_ip(request) or '-'}"
    espera = _tentativas.travado(chave)
    if espera:
        minutos = (espera + 59) // 60
        raise HTTPException(
            status.HTTP_429_TOO_MANY_REQUESTS,
            f"Muitas tentativas erradas. Tente de novo em {minutos} min.",
        )
    registro = repo.por_credencial(quem)
    # sem usuário (ou sem senha), confere contra um resumo qualquer: o tempo da resposta não
    # entrega quem existe no sistema
    guardado = registro.senha_hash if registro and registro.senha_hash else _RESUMO_FALSO
    if not confere(dados.senha, guardado) or registro is None or not registro.senha_hash:
        _tentativas.errou(chave)
        raise HTTPException(status.HTTP_401_UNAUTHORIZED, "Usuário ou senha incorretos.")
    if not registro.ativo:
        get_log_acessos().registrar(
            Acesso(registro.login, registro.nome, Resultado.BARRADO, ORIGEM_SENHA, _ip(request))
        )
        raise HTTPException(
            status.HTTP_403_FORBIDDEN, "Seu acesso foi removido. Fale com um admin do sistema."
        )
    _tentativas.acertou(chave)
    return abrir_sessao(request, registro, settings, ORIGEM_SENHA)


class Instalacao(BaseModel):
    codigo: str = Field(min_length=1, max_length=100)  # mostrado no terminal da API
    nome: str = Field(min_length=1, max_length=200)
    email: str = Field(min_length=3, max_length=320, pattern=r"^[^@\s]+@[^@\s]+$")
    senha: str = Field(min_length=1, max_length=200)


@router.post("/auth/instalacao", status_code=status.HTTP_201_CREATED)
def instalar(
    dados: Instalacao, request: Request, repo: RepoUsuariosDep, settings: SettingsDep
) -> UsuarioLogado:
    """Instalação nova: cria o primeiro admin e já entra com ele."""
    if not settings.login_senha or settings.dev_login_ativo or repo.tem_admin(settings.grupo_dev):
        raise HTTPException(status.HTTP_409_CONFLICT, "O sistema já foi instalado.")
    esperado = codigo_instalacao(request)
    if not esperado or not hmac.compare_digest(dados.codigo.strip().encode(), esperado.encode()):
        raise HTTPException(
            status.HTTP_403_FORBIDDEN,
            "Código de instalação incorreto. Ele aparece no terminal (log) do servidor.",
        )
    try:
        conferir_forca(dados.senha)
        registro = repo.criar_primeiro_admin(dados.nome, dados.email, gerar_resumo(dados.senha))
    except (SenhaFraca, RegraUsuarioViolada) as erro:
        raise HTTPException(status.HTTP_422_UNPROCESSABLE_ENTITY, str(erro)) from erro
    request.app.state.codigo_instalacao = None  # vale uma vez só
    return abrir_sessao(request, registro, settings, ORIGEM_SENHA)


class TrocaSenha(BaseModel):
    atual: str = Field(min_length=1, max_length=200)
    nova: str = Field(min_length=1, max_length=200)


@router.post("/auth/senha")
def trocar_senha(
    dados: TrocaSenha,
    request: Request,
    usuario: UsuarioDep,
    repo: RepoUsuariosDep,
    settings: SettingsDep,
) -> UsuarioLogado:
    registro = repo.obter(usuario.id)
    if registro is None or registro.senha_hash is None:
        raise HTTPException(
            status.HTTP_409_CONFLICT, "Sua conta entra pelo login da empresa, sem senha daqui."
        )
    if not confere(dados.atual, registro.senha_hash):
        raise HTTPException(status.HTTP_422_UNPROCESSABLE_ENTITY, "A senha atual não confere.")
    if dados.nova == dados.atual:
        raise HTTPException(
            status.HTTP_422_UNPROCESSABLE_ENTITY, "A nova senha precisa ser diferente da atual."
        )
    try:
        conferir_forca(dados.nova)
    except SenhaFraca as erro:
        raise HTTPException(status.HTTP_422_UNPROCESSABLE_ENTITY, str(erro)) from erro
    registro = repo.definir_senha(usuario.id, gerar_resumo(dados.nova), False, usuario.login)
    novo = usuario_da_sessao(registro, settings)
    gravar_sessao(request, registro, novo)  # esta sessão continua; as outras caem
    return novo


# ---------- login corporativo (OIDC) ----------


@router.get("/auth/login")
async def login_oidc(request: Request, settings: SettingsDep) -> Any:
    if not settings.oidc_configurado:
        raise HTTPException(
            status.HTTP_503_SERVICE_UNAVAILABLE, "Login corporativo não configurado"
        )
    destino = str(request.url_for("callback"))
    return await getattr(request.app.state.oauth, PROVEDOR).authorize_redirect(request, destino)


@router.get("/auth/callback", name="callback")
async def callback(request: Request, repo: RepoUsuariosDep, settings: SettingsDep) -> Any:
    try:
        token = await getattr(request.app.state.oauth, PROVEDOR).authorize_access_token(request)
    except OAuthError as erro:
        raise HTTPException(status.HTTP_401_UNAUTHORIZED, f"Login recusado: {erro.error}") from erro
    claims = dict(token.get("userinfo") or {})
    iniciar_sessao(request, perfil_do_token(claims), repo, settings, ORIGEM_OIDC)
    return RedirectResponse("/", status_code=status.HTTP_303_SEE_OTHER)


@router.post("/auth/logout")
def logout(request: Request) -> dict[str, bool]:
    registrar_saida(request)
    request.session.clear()
    return {"ok": True}


# ---------- login simulado (só em desenvolvimento) ----------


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
    if not dev_login_liberado(request, settings):
        raise HTTPException(status.HTTP_404_NOT_FOUND)
    login = dados.login.strip().lower()
    admins = {a.strip().lower() for a in settings.dev_login_admins}
    grupos = (settings.grupo_dev,) if login in admins else ()
    perfil = PerfilExterno(login=login, nome=_nome_do_login(login), email=None, grupos=grupos)
    return iniciar_sessao(request, perfil, repo, settings, origem="Login de desenvolvimento")


@router.get("/api/me")
def me(usuario: UsuarioDep) -> UsuarioLogado:
    return usuario
