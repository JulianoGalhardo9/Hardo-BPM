# ruff: noqa: E402
import os

os.environ["BPM_ARQUIVO_DADOS"] = ""  # os testes nunca leem nem gravam o arquivo do protótipo

from collections.abc import Iterator

import pytest
from fastapi.testclient import TestClient

from app.api import deps, processos
from app.api.deps import get_repositorio_usuarios
from app.config import Ambiente, Settings, get_settings
from app.infra.anexos import AnexosMemoria
from app.infra.avisos import AvisosMemoria
from app.infra.email import CaixaEmails, EnviadorEmail
from app.infra.exemplos import funcoes_exemplo
from app.infra.funcoes import RepositorioFuncoesMemoria
from app.infra.lojas import RepositorioLojasMemoria
from app.infra.usuarios import RepositorioUsuariosMemoria
from app.main import create_app


@pytest.fixture
def repo() -> RepositorioUsuariosMemoria:
    return RepositorioUsuariosMemoria()


def _cliente(settings: Settings, repo: RepositorioUsuariosMemoria) -> Iterator[TestClient]:
    deps._repo_funcoes = RepositorioFuncoesMemoria(funcoes_exemplo())  # cada teste do zero
    deps._avisos = AvisosMemoria()
    deps._anexos = AnexosMemoria()
    # e-mails: nunca saem nos testes (sem SMTP nas configurações de teste) e ficam na caixa
    deps._emails = CaixaEmails()
    deps._enviador = EnviadorEmail(lambda: deps._emails, lambda: settings, em_segundo_plano=False)
    processos._lojas = RepositorioLojasMemoria(
        lambda: processos._catalogo.listar("CAD_LISTA_LOJAS", {})
    )
    app = create_app(settings)
    app.dependency_overrides[get_settings] = lambda: settings
    app.dependency_overrides[get_repositorio_usuarios] = lambda: repo
    with TestClient(app) as cliente:
        yield cliente


@pytest.fixture
def cliente(repo: RepositorioUsuariosMemoria) -> Iterator[TestClient]:
    yield from _cliente(Settings(ambiente=Ambiente.DESENVOLVIMENTO, _env_file=None), repo)


@pytest.fixture
def cliente_producao(repo: RepositorioUsuariosMemoria) -> Iterator[TestClient]:
    settings = Settings(
        ambiente=Ambiente.PRODUCAO,
        session_secret="segredo-de-teste-producao",
        okta_issuer="https://exemplo.okta.com/oauth2/default",
        okta_client_id="cliente",
        okta_client_secret="segredo",
        _env_file=None,
    )
    yield from _cliente(settings, repo)
