import pytest
from fastapi.testclient import TestClient
from pydantic import ValidationError

from app.config import Ambiente, Settings, get_settings
from app.infra.oidc import perfil_do_token
from app.infra.usuarios import RepositorioUsuariosMemoria


def test_health(cliente: TestClient) -> None:
    r = cliente.get("/health")
    assert r.status_code == 200
    assert r.json() == {"status": "ok", "ambiente": "dev"}


def test_sem_login_retorna_401(cliente: TestClient) -> None:
    assert cliente.get("/api/me").status_code == 401
    assert cliente.get("/api/processos").status_code == 401


def test_dev_login_e_sem_solicitacoes(
    cliente: TestClient, repo: RepositorioUsuariosMemoria
) -> None:
    r = cliente.post("/auth/dev-login", json={"login": "Ana.Silva"})
    assert r.status_code == 200
    assert r.json()["login"] == "ana.silva"
    assert r.json()["eh_dev"] is False
    assert [u.login for u in repo.listar()] == ["ana.silva"]

    me = cliente.get("/api/me").json()
    assert me["nome"] == "Ana Silva"

    assert cliente.get("/api/pedidos/meus").json() == []


def test_usuario_fora_do_grupo_dev(cliente: TestClient) -> None:
    r = cliente.post("/auth/dev-login", json={"login": "joao"})
    assert r.json()["eh_dev"] is False


def test_logout_encerra_sessao(cliente: TestClient) -> None:
    cliente.post("/auth/dev-login", json={"login": "joao"})
    assert cliente.get("/api/me").status_code == 200
    cliente.post("/auth/logout")
    assert cliente.get("/api/me").status_code == 401


def test_config_login_em_dev(cliente: TestClient) -> None:
    assert cliente.get("/auth/config").json() == {
        "senha": True,
        "oidc": False,
        "oidc_nome": "",
        "dev_login": True,
        "precisa_instalar": False,
        "ambiente": "dev",
        "pode_trocar_modo": True,
    }


def test_dev_login_nao_existe_em_producao(cliente_producao: TestClient) -> None:
    r = cliente_producao.post("/auth/dev-login", json={"login": "admin"})
    assert r.status_code == 404
    assert cliente_producao.get("/auth/config").json() == {
        "senha": True,
        "oidc": True,
        "oidc_nome": "Entrar com a conta da empresa",
        "dev_login": False,
        "precisa_instalar": True,  # instalação nova: ainda sem admin
        "ambiente": "prod",
        "pode_trocar_modo": False,
    }


def test_login_corporativo_nao_configurado_em_dev(cliente: TestClient) -> None:
    assert cliente.get("/auth/login").status_code == 503


def test_producao_exige_segredos() -> None:
    with pytest.raises(ValidationError):
        Settings(ambiente=Ambiente.PRODUCAO, _env_file=None)
    with pytest.raises(ValidationError):  # sem senha e sem login corporativo: ninguém entra
        Settings(
            ambiente=Ambiente.PRODUCAO, session_secret="x" * 40, login_senha=False, _env_file=None
        )


def test_variaveis_antigas_do_okta_continuam_valendo(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("BPM_OKTA_ISSUER", "https://exemplo.okta.com")
    monkeypatch.setenv("BPM_OKTA_CLIENT_ID", "c")
    monkeypatch.setenv("BPM_OKTA_CLIENT_SECRET", "s")
    assert Settings(_env_file=None).oidc_configurado


def test_perfil_do_token_okta() -> None:
    perfil = perfil_do_token(
        {
            "sub": "00u1",
            "preferred_username": "Maria.Souza@empresa.com.br",
            "name": "Maria Souza",
            "email": "maria.souza@empresa.com.br",
            "groups": ["BPM-DEV", "Lojas"],
        }
    )
    assert perfil.login == "maria.souza@empresa.com.br"
    assert perfil.nome == "Maria Souza"
    assert perfil.grupos == ("BPM-DEV", "Lojas")


def test_perfil_do_token_sem_grupos() -> None:
    perfil = perfil_do_token({"sub": "00u2"})
    assert perfil.login == "00u2"
    assert perfil.grupos == ()


def test_homologacao_sem_dev_login(monkeypatch: pytest.MonkeyPatch) -> None:
    from fastapi.testclient import TestClient as Cliente

    from app.main import create_app

    hml = Settings(
        ambiente=Ambiente.HOMOLOGACAO,
        session_secret="x" * 40,
        dev_login_habilitado=True,
        _env_file=None,
    )
    app = create_app(hml)
    app.dependency_overrides[get_settings] = lambda: hml
    with Cliente(app) as c:
        r = c.get("/auth/config")
        assert r.json()["dev_login"] is False


def test_dev_sem_banco_usa_memoria() -> None:
    from fastapi.testclient import TestClient as Cliente

    from app.main import create_app

    dev = Settings(_env_file=None)
    app = create_app(dev)
    app.dependency_overrides[get_settings] = lambda: dev
    with Cliente(app) as c:
        r = c.post("/auth/dev-login", json={"login": "x"})
        assert r.status_code == 200
        assert c.get("/api/processos").status_code == 200


def test_admin_exige_login(cliente: TestClient) -> None:
    assert cliente.get("/api/admin/areas").status_code == 401


def test_admin_bloqueado_para_quem_nao_e_dev(cliente: TestClient) -> None:
    cliente.post("/auth/dev-login", json={"login": "loja"})
    r = cliente.get("/api/admin/areas")
    assert r.status_code == 403


def test_admin_liberado_para_dev(cliente: TestClient) -> None:
    cliente.post("/auth/dev-login", json={"login": "Admin"})
    r = cliente.get("/api/admin/areas")
    assert r.status_code == 200
    assert {a["id"] for a in r.json()} == {"usuarios", "construtor", "catalogo"}


def test_grupo_dev_configuravel(repo: RepositorioUsuariosMemoria) -> None:
    from app.api.deps import get_repositorio_usuarios
    from app.main import create_app

    s = Settings(grupo_dev="TI-Sistemas", dev_login_admins=["maria"], _env_file=None)
    app = create_app(s)
    app.dependency_overrides[get_settings] = lambda: s
    app.dependency_overrides[get_repositorio_usuarios] = lambda: repo
    with TestClient(app) as c:
        c.post("/auth/dev-login", json={"login": "admin"})
        assert c.get("/api/admin/areas").status_code == 403
        r = c.post("/auth/dev-login", json={"login": "maria"})
        assert r.json()["grupos"] == ["TI-Sistemas"]
        assert c.get("/api/admin/areas").status_code == 200


def test_dev_login_deduz_nome_do_login(cliente: TestClient) -> None:
    r = cliente.post("/auth/dev-login", json={"login": "maria.souza@empresa.com.br"})
    assert r.json()["nome"] == "Maria Souza"


def test_dev_login_admin_ignora_grupos_enviados(cliente: TestClient) -> None:
    r = cliente.post("/auth/dev-login", json={"login": "loja", "grupos": ["BPM-DEV"]})
    assert r.json()["eh_dev"] is False


def test_modo_producao_so_em_dev(cliente: TestClient) -> None:
    cliente.post("/auth/dev-login", json={"login": "loja"})
    assert cliente.put("/api/admin/modo", json={"modo": "prod"}).status_code == 403
    cliente.post("/auth/dev-login", json={"login": "admin"})
    assert cliente.put("/api/admin/modo", json={"modo": "prod"}).status_code == 200
    assert cliente.get("/auth/config").json()["ambiente"] == "prod"
    assert cliente.get("/auth/config").json()["dev_login"] is True  # continua entrando
    assert cliente.put("/api/admin/modo", json={"modo": "dev"}).status_code == 200
    assert cliente.get("/auth/config").json()["ambiente"] == "dev"


def test_login_de_teste_so_vale_no_proprio_computador(cliente: TestClient) -> None:
    from fastapi.testclient import TestClient as Cliente

    de_fora = Cliente(cliente.app, client=("203.0.113.9", 5000))
    assert de_fora.get("/auth/config").json()["dev_login"] is False
    assert de_fora.post("/auth/dev-login", json={"login": "admin"}).status_code == 404
    assert cliente.post("/auth/dev-login", json={"login": "admin"}).status_code == 200


def test_cabecalhos_de_seguranca(cliente: TestClient) -> None:
    r = cliente.get("/health")
    assert r.headers["X-Frame-Options"] == "DENY"
    assert r.headers["X-Content-Type-Options"] == "nosniff"
    assert "frame-ancestors 'none'" in r.headers["Content-Security-Policy"]


def test_segredo_da_sessao_em_dev_nunca_e_o_padrao() -> None:
    s = Settings(_env_file=None)
    assert s.segredo_sessao != s.session_secret.get_secret_value()
    assert s.segredo_sessao != s.segredo_sessao  # um novo a cada vez que a API sobe
