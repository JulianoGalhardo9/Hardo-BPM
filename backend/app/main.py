"""Ponto de entrada da API: uvicorn app.main:app"""

import asyncio
import logging
import secrets
from collections.abc import AsyncIterator, Awaitable, Callable
from contextlib import asynccontextmanager, suppress
from pathlib import Path
from typing import Any

from fastapi import FastAPI, Request, Response
from fastapi.staticfiles import StaticFiles
from starlette.concurrency import run_in_threadpool
from starlette.exceptions import HTTPException as StarletteHTTPException
from starlette.middleware.sessions import SessionMiddleware

from app.api import admin, auth, construtor, deps, fontes, pedidos, processos, suporte
from app.catalogo.banco import ExportadorSql
from app.catalogo.catalogo import Catalogo
from app.config import Settings, get_settings
from app.infra.armazem import ArmazemBanco
from app.infra.exemplos import funcoes_exemplo, processos_exemplo, usuarios_exemplo
from app.infra.funcoes import RepositorioFuncoesMemoria
from app.infra.logs import configurar_logs
from app.infra.oidc import criar_oauth
from app.infra.processos_memoria import RepositorioProcessosMemoria
from app.infra.usuarios import RepositorioUsuariosMemoria

_ALTERA = {"POST", "PUT", "PATCH", "DELETE"}
INTERVALO_PRAZOS = 300  # segundos entre uma conferência de prazos vencidos e outra
_log = logging.getLogger(__name__)


def completar_exemplos() -> None:
    """Banco gravado antes de um exemplo novo existir (ex.: o RH.01): entram o processo, as
    pessoas e as funções que faltam. Nada que já está lá é mudado."""
    for p in processos_exemplo():
        processos._repo.incluir_exemplo(p)
    usuarios = deps._repo_memoria
    logins = {u.login for u in usuarios.listar()}
    for u in usuarios_exemplo():
        if u.login not in logins:
            usuarios.incluir_exemplo(u)
    funcoes = deps._repo_funcoes
    ids = {f.id for f in funcoes.listar()}
    for f in funcoes_exemplo():
        if f.id not in ids:
            funcoes.incluir_exemplo(f)


async def conferir_prazos(armazem: ArmazemBanco | None) -> None:
    """Job da API: etapas com prazo vencido seguem para "se o prazo vencer, ir para"."""
    while True:
        await asyncio.sleep(INTERVALO_PRAZOS)
        try:
            mudaram = processos.vencer_prazos(
                processos._repo,
                processos._catalogo,
                deps._repo_memoria,
                deps._repo_funcoes,
            )
            if mudaram:
                _log.info("prazos vencidos: %s", ", ".join(mudaram))
                if armazem:
                    await run_in_threadpool(armazem.salvar)
        except Exception:  # o job não pode morrer por um pedido com problema
            _log.exception("erro ao conferir prazos")


def armazem_da_api(url: str) -> ArmazemBanco:
    """Os repositórios em memória que vão para o banco (lidos na hora: os testes os trocam)."""
    return ArmazemBanco(
        url,
        {
            "usuarios": lambda: deps._repo_memoria,
            "funcoes": lambda: deps._repo_funcoes,
            "acessos": lambda: deps._log_acessos,
            "avisos": lambda: deps._avisos,
            "anexos": lambda: deps._anexos,
            "emails": lambda: deps._emails,
            "processos": lambda: processos._repo,
            "lojas": lambda: processos._lojas,
            "fontes": lambda: processos._catalogo.fontes,
        },
    )


def preparar_repositorios(com_exemplos: bool) -> None:
    """Repositórios novos. Sem exemplos, a instalação de uma empresa começa vazia (o primeiro
    admin é criado na tela de login); depois o armazém traz o que já está no banco."""
    processos._repo = RepositorioProcessosMemoria(processos_exemplo() if com_exemplos else [])
    deps._repo_memoria = RepositorioUsuariosMemoria(usuarios_exemplo() if com_exemplos else None)
    deps._repo_funcoes = RepositorioFuncoesMemoria(funcoes_exemplo() if com_exemplos else [])


class Telas(StaticFiles):
    """Serve as telas compiladas; caminhos das telas (ex.: /processos) devolvem o index.html."""

    async def get_response(self, path: str, scope: Any) -> Response:
        try:
            return await super().get_response(path, scope)
        except StarletteHTTPException as erro:
            if erro.status_code != 404:
                raise
            return await super().get_response("index.html", scope)


def create_app(settings: Settings | None = None) -> FastAPI:
    settings = settings or get_settings()
    configurar_logs()

    preparar_repositorios(settings.carregar_exemplos)
    processos._catalogo = Catalogo(settings, com_exemplos=settings.carregar_exemplos)
    principal = processos._catalogo.principal
    if settings.exportacao_gravar and principal is not None and principal.dialeto == "mssql":
        # Exportar dados ligado de propósito: grava nas tabelas configuradas em cada processo
        processos.EXPORTADOR = ExportadorSql(principal)
    url = settings.url_banco
    armazem = armazem_da_api(url) if url else None

    @asynccontextmanager
    async def ciclo(_app: FastAPI) -> AsyncIterator[None]:
        if armazem and armazem.carregar() and settings.carregar_exemplos:
            completar_exemplos()
        if (
            settings.login_senha
            and not settings.dev_login_ativo
            and not deps._repo_memoria.tem_admin(settings.grupo_dev)
        ):
            _app.state.codigo_instalacao = secrets.token_hex(4).upper()
            _log.warning(
                "INSTALAÇÃO NOVA: abra o sistema no navegador e crie o primeiro admin "
                "com o código de instalação %s",
                _app.state.codigo_instalacao,
            )
        job = asyncio.create_task(conferir_prazos(armazem))
        yield
        job.cancel()
        with suppress(asyncio.CancelledError):
            await job

    app = FastAPI(title="Hardo BPM", version="1.0.0", lifespan=ciclo)
    if settings.dev_login_ativo:
        _log.warning(
            "MODO DE DESENVOLVIMENTO: login de teste sem senha (só deste computador). "
            "Para uso real, defina BPM_AMBIENTE=prod no backend/.env."
        )

    @app.middleware("http")
    async def _cabecalhos_de_seguranca(
        req: Request, seguir: Callable[[Request], Awaitable[Response]]
    ) -> Response:
        resposta = await seguir(req)
        # ninguém põe o sistema dentro de outro site (clickjacking) nem adivinha tipos
        resposta.headers.setdefault("X-Frame-Options", "DENY")
        resposta.headers.setdefault("Content-Security-Policy", "frame-ancestors 'none'")
        resposta.headers.setdefault("X-Content-Type-Options", "nosniff")
        resposta.headers.setdefault("Referrer-Policy", "same-origin")
        return resposta

    if armazem:

        @app.middleware("http")
        async def _guardar(
            req: Request, seguir: Callable[[Request], Awaitable[Response]]
        ) -> Response:
            resposta = await seguir(req)
            if req.method in _ALTERA or req.url.path.startswith("/auth"):
                # depois de toda alteração (e de entrar/sair, pelo log), fora do laço de eventos
                # para não travar as outras requisições; uma falha aqui não vira erro na tela
                try:
                    await run_in_threadpool(armazem.salvar)
                except Exception:
                    _log.exception("não deu para gravar no banco")
            return resposta

    app.state.oauth = criar_oauth(settings)
    app.add_middleware(
        SessionMiddleware,
        secret_key=settings.segredo_sessao,
        session_cookie="bpm_sessao",
        max_age=settings.session_max_age_horas * 3600,
        same_site="lax",
        https_only=settings.cookie_so_https,
    )

    @app.get("/health", tags=["operação"])
    def health() -> dict[str, str]:
        return {"status": "ok", "ambiente": settings.ambiente.value}

    app.include_router(auth.router)
    app.include_router(processos.router)
    app.include_router(pedidos.router)
    app.include_router(admin.router)
    app.include_router(construtor.router)
    app.include_router(suporte.router)
    app.include_router(fontes.router)

    telas = Path(settings.pasta_telas)
    if (telas / "index.html").exists():  # instalação: a API também serve as telas compiladas
        app.mount("/", Telas(directory=telas, html=True), name="telas")
    return app


app = create_app()
