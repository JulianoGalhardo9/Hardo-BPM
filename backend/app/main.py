"""Ponto de entrada da API: uvicorn app.main:app"""

import asyncio
import logging
from collections.abc import AsyncIterator, Awaitable, Callable
from contextlib import asynccontextmanager, suppress

from fastapi import FastAPI, Request, Response
from fastapi.responses import JSONResponse
from starlette.concurrency import run_in_threadpool
from starlette.middleware.sessions import SessionMiddleware

from app.api import admin, auth, construtor, deps, pedidos, processos, suporte
from app.config import Ambiente, Settings, get_settings
from app.infra.db import BancoNaoConfigurado
from app.infra.exemplos import funcoes_exemplo, processos_exemplo, usuarios_exemplo
from app.infra.logs import configurar_logs
from app.infra.okta import criar_oauth
from app.infra.persistencia import ArquivoDados

_ALTERA = {"POST", "PUT", "PATCH", "DELETE"}
INTERVALO_PRAZOS = 300  # segundos entre uma conferência de prazos vencidos e outra
_log = logging.getLogger(__name__)


def completar_exemplos() -> None:
    """Arquivo do protótipo gravado antes de um exemplo novo existir (ex.: o RH.01): entram
    o processo, as pessoas e as funções que faltam. Nada que já está lá é mudado."""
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


async def conferir_prazos(arquivo: ArquivoDados | None) -> None:
    """Job do protótipo: etapas com prazo vencido seguem para "se o prazo vencer, ir para".
    No MVP vira o worker (APScheduler) descrito no CLAUDE.md."""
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
                if arquivo:
                    arquivo.salvar()
        except Exception:  # o job não pode morrer por um pedido com problema
            _log.exception("erro ao conferir prazos")


def arquivo_do_prototipo(caminho: str) -> ArquivoDados:
    """Os repositórios em memória que vão para o arquivo (lidos na hora: os testes os trocam)."""
    return ArquivoDados(
        caminho,
        {
            "usuarios": lambda: deps._repo_memoria,
            "funcoes": lambda: deps._repo_funcoes,
            "acessos": lambda: deps._log_acessos,
            "avisos": lambda: deps._avisos,
            "anexos": lambda: deps._anexos,
            "emails": lambda: deps._emails,
            "processos": lambda: processos._repo,
            "lojas": lambda: processos._lojas,
        },
    )


def create_app(settings: Settings | None = None) -> FastAPI:
    settings = settings or get_settings()
    configurar_logs()

    arquivo = arquivo_do_prototipo(settings.arquivo_dados) if settings.guardar_em_arquivo else None

    @asynccontextmanager
    async def ciclo(_app: FastAPI) -> AsyncIterator[None]:
        if arquivo and arquivo.carregar():
            completar_exemplos()
        job = asyncio.create_task(conferir_prazos(arquivo))
        yield
        job.cancel()
        with suppress(asyncio.CancelledError):
            await job

    app = FastAPI(title="Hardo BPM", version="0.1.0", lifespan=ciclo)

    if arquivo:

        @app.middleware("http")
        async def _guardar(
            req: Request, seguir: Callable[[Request], Awaitable[Response]]
        ) -> Response:
            resposta = await seguir(req)
            if req.method in _ALTERA or req.url.path.startswith("/auth"):
                # depois de toda alteração (e de entrar/sair, pelo log), fora do laço de eventos
                # para não travar as outras requisições; uma falha aqui não vira erro na tela
                try:
                    await run_in_threadpool(arquivo.salvar)
                except Exception:
                    _log.exception("não deu para guardar o arquivo do protótipo")
            return resposta

    app.state.oauth = criar_oauth(settings)
    app.add_middleware(
        SessionMiddleware,
        secret_key=settings.session_secret.get_secret_value(),
        session_cookie="bpm_sessao",
        max_age=settings.session_max_age_horas * 3600,
        same_site="lax",
        https_only=settings.ambiente != Ambiente.DESENVOLVIMENTO,
    )

    @app.exception_handler(BancoNaoConfigurado)
    def _banco_nao_configurado(_req: Request, erro: BancoNaoConfigurado) -> JSONResponse:
        return JSONResponse({"detail": str(erro)}, status_code=503)

    @app.get("/health", tags=["operação"])
    def health() -> dict[str, str]:
        return {"status": "ok", "ambiente": settings.ambiente.value}

    app.include_router(auth.router)
    app.include_router(processos.router)
    app.include_router(pedidos.router)
    app.include_router(admin.router)
    app.include_router(construtor.router)
    app.include_router(suporte.router)
    return app


app = create_app()
