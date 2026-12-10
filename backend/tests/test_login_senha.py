"""Login com e-mail e senha: instalação (primeiro admin), senha provisória e travas."""

from collections.abc import Iterator

import pytest
from fastapi.testclient import TestClient

from app.api import auth, deps
from app.config import Ambiente, Settings
from app.infra.senhas import Tentativas, confere, gerar_resumo
from app.infra.usuarios import RepositorioUsuariosMemoria
from tests.conftest import _cliente

SENHA = "senha-forte-1"


@pytest.fixture
def prod(repo: RepositorioUsuariosMemoria) -> Iterator[TestClient]:
    """Instalação de uma empresa: produção, sem exemplos, só login com senha."""
    auth._tentativas = Tentativas()
    s = Settings(ambiente=Ambiente.PRODUCAO, session_secret="x" * 40, _env_file=None)
    yield from _cliente(s, repo)


def _codigo(c: TestClient) -> str:
    return str(c.app.state.codigo_instalacao)  # type: ignore[attr-defined]


def _instalar(c: TestClient) -> None:
    dados = {"nome": "Maria Admin", "email": "maria@empresa.com", "senha": SENHA}
    r = c.post("/auth/instalacao", json={**dados, "codigo": _codigo(c)})
    assert r.status_code == 201, r.text


def test_resumo_da_senha() -> None:
    guardado = gerar_resumo(SENHA)
    assert SENHA not in guardado and guardado.startswith("scrypt$")
    assert confere(SENHA, guardado) and not confere("outra-senha-1", guardado)
    assert not confere(SENHA, None) and not confere(SENHA, "lixo")


def test_instalacao_cria_o_primeiro_admin_uma_vez(prod: TestClient) -> None:
    assert prod.get("/auth/config").json()["precisa_instalar"] is True
    dados = {"nome": "M", "email": "m@empresa.com", "senha": SENHA}
    # sem o código do terminal do servidor, ninguém vira admin
    r = prod.post("/auth/instalacao", json={**dados, "codigo": "ERRADO"})
    assert r.status_code == 403 and "terminal" in r.json()["detail"]
    fraca = {**dados, "senha": "1234", "codigo": _codigo(prod)}
    assert prod.post("/auth/instalacao", json=fraca).status_code == 422
    _instalar(prod)
    me = prod.get("/api/me").json()
    assert me["eh_dev"] is True and me["tem_senha"] is True
    assert prod.get("/auth/config").json()["precisa_instalar"] is False
    # depois de instalado, ninguém cria outro "primeiro admin"
    outro = {"nome": "X", "email": "x@empresa.com", "senha": SENHA, "codigo": "QUALQUER"}
    assert prod.post("/auth/instalacao", json=outro).status_code == 409


def test_login_com_senha_e_saida(prod: TestClient) -> None:
    _instalar(prod)
    prod.post("/auth/logout")
    errado = {"usuario": "maria@empresa.com", "senha": "nao-e-essa-1"}
    assert prod.post("/auth/login", json=errado).status_code == 401
    certo = {"usuario": "MARIA@empresa.com", "senha": SENHA}
    r = prod.post("/auth/login", json=certo)
    assert r.status_code == 200 and r.json()["nome"] == "Maria Admin"
    prod.post("/auth/logout")
    saida, entrada = deps.get_log_acessos().listar()[:2]
    assert (saida.resultado, saida.origem) == ("saiu", "Senha")
    assert (entrada.resultado, entrada.origem) == ("entrou", "Senha")


def test_muitas_tentativas_travam_o_login(prod: TestClient) -> None:
    _instalar(prod)
    prod.post("/auth/logout")
    errado = {"usuario": "maria@empresa.com", "senha": "nao-e-essa-1"}
    for _ in range(5):
        assert prod.post("/auth/login", json=errado).status_code == 401
    certo = {"usuario": "maria@empresa.com", "senha": SENHA}
    r = prod.post("/auth/login", json=certo)  # nem a certa entra enquanto está travado
    assert r.status_code == 429 and "min" in r.json()["detail"]


def test_senha_provisoria_obriga_a_trocar(prod: TestClient) -> None:
    _instalar(prod)
    r = prod.post(
        "/api/admin/usuarios",
        json={"email": "joao@empresa.com", "nome": "João", "senha": "provisoria-1"},
    )
    assert r.status_code == 201 and r.json()["trocar_senha"] is True
    prod.post("/auth/logout")
    r = prod.post("/auth/login", json={"usuario": "joao@empresa.com", "senha": "provisoria-1"})
    assert r.json()["trocar_senha"] is True
    # até trocar, só dá para ver quem é e trocar a senha
    assert prod.get("/api/processos").status_code == 403
    assert prod.get("/api/me").status_code == 200
    mesma = {"atual": "provisoria-1", "nova": "provisoria-1"}
    assert prod.post("/auth/senha", json=mesma).status_code == 422
    errada = {"atual": "nao-sei-1", "nova": "minha-senha-2"}
    assert prod.post("/auth/senha", json=errada).status_code == 422
    r = prod.post("/auth/senha", json={"atual": "provisoria-1", "nova": "minha-senha-2"})
    assert r.status_code == 200 and r.json()["trocar_senha"] is False
    assert prod.get("/api/processos").status_code == 200


def test_admin_redefine_a_senha(prod: TestClient, repo: RepositorioUsuariosMemoria) -> None:
    _instalar(prod)
    joao = prod.post("/api/admin/usuarios", json={"email": "joao@empresa.com"}).json()
    assert joao["tem_senha"] is False  # sem senha: entraria só pelo login corporativo
    r = prod.post(f"/api/admin/usuarios/{joao['id']}/senha", json={"senha": "curta"})
    assert r.status_code == 422
    r = prod.post(f"/api/admin/usuarios/{joao['id']}/senha", json={"senha": "esqueci-1"})
    assert r.json()["tem_senha"] is True and r.json()["trocar_senha"] is True
    assert "definiu_senha" in [e.acao for e in repo.historico()]


def test_usuario_removido_nao_entra_com_senha(prod: TestClient) -> None:
    _instalar(prod)
    r = prod.post("/api/admin/usuarios", json={"email": "joao@empresa.com", "senha": "joao-123a"})
    prod.delete(f"/api/admin/usuarios/{r.json()['id']}")
    prod.post("/auth/logout")
    r = prod.post("/auth/login", json={"usuario": "joao@empresa.com", "senha": "joao-123a"})
    assert r.status_code == 403


def test_sem_login_com_senha_a_rota_nao_existe(repo: RepositorioUsuariosMemoria) -> None:
    s = Settings(
        ambiente=Ambiente.PRODUCAO,
        session_secret="x" * 40,
        login_senha=False,
        oidc_issuer="https://exemplo.okta.com",
        oidc_client_id="c",
        oidc_client_secret="s",
        _env_file=None,
    )
    for c in _cliente(s, repo):
        assert c.post("/auth/login", json={"usuario": "a", "senha": "b"}).status_code == 404
        assert c.get("/auth/config").json()["precisa_instalar"] is False


def test_trocar_a_senha_derruba_as_outras_sessoes(prod: TestClient) -> None:
    _instalar(prod)
    prod.post("/api/admin/usuarios", json={"email": "joao@empresa.com", "senha": "provisoria-1"})
    prod.post("/auth/logout")
    entrar = {"usuario": "joao@empresa.com", "senha": "provisoria-1"}
    prod.post("/auth/login", json=entrar)
    prod.post("/auth/senha", json={"atual": "provisoria-1", "nova": "minha-senha-2"})
    assert prod.get("/api/processos").status_code == 200  # quem trocou continua
    outro = TestClient(prod.app, base_url="https://testserver")
    outro.post("/auth/login", json={"usuario": "joao@empresa.com", "senha": "minha-senha-2"})
    assert outro.get("/api/me").status_code == 200
    prod.post("/auth/senha", json={"atual": "minha-senha-2", "nova": "outra-senha-3"})
    r = outro.get("/api/me")  # a sessão aberta com a senha antiga cai
    assert r.status_code == 401 and "senha mudou" in r.json()["detail"]


def test_tirar_o_admin_vale_na_hora(prod: TestClient) -> None:
    _instalar(prod)
    joao = prod.post(
        "/api/admin/usuarios",
        json={"email": "joao@empresa.com", "senha": "joao-senha-1", "perfil": "admin"},
    ).json()
    outro = TestClient(prod.app, base_url="https://testserver")
    outro.post("/auth/login", json={"usuario": "joao@empresa.com", "senha": "joao-senha-1"})
    outro.post("/auth/senha", json={"atual": "joao-senha-1", "nova": "joao-senha-2"})
    assert outro.get("/api/admin/usuarios").status_code == 200
    prod.patch(f"/api/admin/usuarios/{joao['id']}", json={"perfil": "usuario"})
    assert outro.get("/api/admin/usuarios").status_code == 403  # sem esperar novo login
