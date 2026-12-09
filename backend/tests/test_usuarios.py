import pytest
from fastapi.testclient import TestClient

from app.infra.usuarios import (
    AcessoRemovido,
    PerfilExterno,
    RegistroUsuario,
    RegraUsuarioViolada,
    RepositorioUsuariosMemoria,
)

DEV = "BPM-DEV"


def _perfil(login: str, grupos: tuple[str, ...] = ()) -> PerfilExterno:
    return PerfilExterno(login=login, nome=login.title(), email=None, grupos=grupos)


def _admin(i: int, login: str) -> RegistroUsuario:
    return RegistroUsuario(i, login, login.title(), None, perfil="admin")


# ---------- Regras (repositório) ----------


def test_cadastro_por_email_e_primeiro_login_herda_perfil() -> None:
    repo = RepositorioUsuariosMemoria()
    repo.cadastrar("Maria.Souza@Empresa.com", "usuario", (), ("102", "101"), por="admin")
    r = repo.sincronizar(_perfil("maria.souza@empresa.com"))
    assert r.perfil == "usuario"
    assert r.lojas == ("101", "102")
    assert not r.eh_admin(DEV)
    assert len(repo.listar()) == 1


def test_acesso_so_usuario_comum_ou_admin_e_subfuncao_para_qualquer_um() -> None:
    repo = RepositorioUsuariosMemoria([_admin(1, "ana")])
    with pytest.raises(RegraUsuarioViolada, match="Acesso inválido"):
        repo.cadastrar("a@x.com", "gerente", (), ("101",), por="ana")
    r = repo.cadastrar("b@x.com", "usuario", (), ("101",), por="ana")
    assert r.lojas == ("101",)
    r = repo.definir_subfuncao(r.id, ("Gama",), (), por="ana")
    assert (r.marcas, r.lojas) == (("Gama",), ())
    repo.definir_perfil(r.id, "admin", por="ana", grupo_dev=DEV)
    assert r.marcas == ("Gama",)  # mudar o acesso não mexe nas lojas
    assert repo.historico()[1].acao == "mudou_subfuncao"


def test_cadastro_duplicado_e_perfil_invalido() -> None:
    repo = RepositorioUsuariosMemoria()
    repo.cadastrar("a@x.com", "usuario", (), (), por="admin")
    with pytest.raises(RegraUsuarioViolada, match="já está cadastrado"):
        repo.cadastrar("A@X.com", "usuario", (), (), por="admin")
    with pytest.raises(RegraUsuarioViolada, match="Acesso inválido"):
        repo.cadastrar("c@x.com", "diretor", (), (), por="admin")


def test_ninguem_tira_o_proprio_admin() -> None:
    repo = RepositorioUsuariosMemoria([_admin(1, "ana"), _admin(2, "bia")])
    with pytest.raises(RegraUsuarioViolada, match="próprio"):
        repo.definir_perfil(1, "usuario", por="ana", grupo_dev=DEV)


def test_ultimo_admin_nao_sai() -> None:
    repo = RepositorioUsuariosMemoria([_admin(1, "ana"), RegistroUsuario(2, "bia", "Bia", None)])
    with pytest.raises(RegraUsuarioViolada, match="pelo menos um admin"):
        repo.definir_perfil(1, "usuario", por="bia", grupo_dev=DEV)


def test_admin_pelo_grupo_conta_e_nao_e_tirado_pela_tela() -> None:
    repo = RepositorioUsuariosMemoria([_admin(1, "ana"), RegistroUsuario(2, "bia", "Bia", None)])
    repo.sincronizar(_perfil("bia", (DEV,)))
    repo.definir_perfil(2, "admin", por="ana", grupo_dev=DEV)  # marcada também na tela
    with pytest.raises(RegraUsuarioViolada, match="grupo"):
        repo.definir_perfil(2, "usuario", por="ana", grupo_dev=DEV)  # segue admin pelo AD


def test_historico_registra_quem_fez() -> None:
    repo = RepositorioUsuariosMemoria([_admin(1, "ana")])
    repo.cadastrar("bia@x.com", "usuario", (), (), por="ana")
    repo.definir_perfil(2, "admin", por="ana", grupo_dev=DEV)
    eventos = [(e.por, e.alvo, e.acao, e.perfil, e.lojas) for e in repo.historico()]
    assert eventos == [
        ("ana", "bia@x.com", "mudou_perfil", "admin", ()),
        ("ana", "bia@x.com", "cadastrou", "usuario", ()),
    ]


# ---------- API ----------


def _entrar(c: TestClient, login: str) -> None:
    assert c.post("/auth/dev-login", json={"login": login}).status_code == 200


def test_api_usuarios_so_para_admin(cliente: TestClient) -> None:
    _entrar(cliente, "loja")
    assert cliente.get("/api/admin/usuarios").status_code == 403
    assert cliente.post("/api/admin/usuarios", json={"email": "x@x.com"}).status_code == 403


def test_api_fluxo_completo(cliente: TestClient) -> None:
    _entrar(cliente, "admin")
    lojas = {x["id"]: x["nome"] for x in cliente.get("/api/admin/lojas").json()}
    assert lojas["101"] == "ALFA CENTRO" and "900" not in lojas

    r = cliente.post(
        "/api/admin/usuarios",
        json={"email": "ger@empresa.com", "lojas": ["101"], "funcoes": ["rh"]},
    )
    assert r.status_code == 201
    novo = r.json()
    assert (novo["perfil"], novo["lojas"], novo["funcoes"]) == ("usuario", ["101"], ["rh"])
    assert novo["cadastrado_por"] == "admin"

    admin = next(u for u in cliente.get("/api/admin/usuarios").json() if u["login"] == "admin")
    assert admin["perfil"] == "admin" and admin["admin_pelo_grupo"]

    # a pessoa entra com o acesso e as lojas na sessão, mas não é admin
    _entrar(cliente, "ger@empresa.com")
    me = cliente.get("/api/me").json()
    assert (me["perfil"], me["lojas"], me["eh_dev"]) == ("usuario", ["101"], False)
    assert cliente.get("/api/admin/usuarios").status_code == 403

    _entrar(cliente, "admin")
    r = cliente.patch(f"/api/admin/usuarios/{novo['id']}", json={"perfil": "admin"})
    assert r.json()["perfil"] == "admin" and r.json()["lojas"] == ["101"]
    url = f"/api/admin/usuarios/{novo['id']}"
    r = cliente.put(f"{url}/subfuncao", json={"marcas": ["Beta"], "lojas": ["101"]})
    assert (r.json()["marcas"], r.json()["lojas"]) == (["Beta"], ["101"])
    r = cliente.put(f"{url}/funcoes", json={"funcoes": ["compras"]})
    assert r.json()["funcoes"] == ["compras"]
    assert cliente.put(f"{url}/funcoes", json={"funcoes": ["nao_existe"]}).status_code == 422
    _entrar(cliente, "ger@empresa.com")
    r = cliente.patch(f"/api/admin/usuarios/{novo['id']}", json={"perfil": "usuario"})
    assert r.status_code == 409  # não pode tirar o próprio admin
    assert len(cliente.get("/api/admin/usuarios/historico").json()) == 3


def test_api_validacoes(cliente: TestClient) -> None:
    _entrar(cliente, "admin")
    url = "/api/admin/usuarios"
    assert cliente.post(url, json={"email": "nao-e-email"}).status_code == 422
    assert cliente.post(url, json={"email": "a@x.com", "perfil": "diretor"}).status_code == 422
    r = cliente.post(url, json={"email": "a@x.com", "lojas": ["999"]})
    assert r.status_code == 422  # loja inexistente
    assert cliente.post(url, json={"email": "a@x.com", "perfil": "gerente"}).status_code == 422
    assert cliente.patch(f"{url}/999", json={"perfil": "admin"}).status_code == 404


def test_gerente_por_marca_cobre_todas_as_lojas_dela(cliente: TestClient) -> None:
    _entrar(cliente, "admin")
    lojas = cliente.get("/api/admin/lojas").json()
    assert {x["marca"] for x in lojas} == {"Alfa", "Beta", "Gama"}
    gama = [x["id"] for x in lojas if x["marca"] == "Gama"]
    r = cliente.post(
        "/api/admin/usuarios",
        json={
            "email": "regional@empresa.com",
            "marcas": ["Gama"],
            "lojas": [gama[0], "101"],  # a loja da Gama é redundante e sai
        },
    )
    assert r.status_code == 201
    u = r.json()
    assert (u["marcas"], u["lojas"], u["total_lojas"]) == (["Gama"], ["101"], len(gama) + 1)
    r = cliente.post(
        "/api/admin/usuarios",
        json={"email": "x@empresa.com", "marcas": ["Zara"]},
    )
    assert r.status_code == 422


# ---------- Remover acesso ----------


def test_remover_acesso_bloqueia_login_e_volta_ao_cadastrar() -> None:
    repo = RepositorioUsuariosMemoria([_admin(1, "admin")])
    ana = repo.sincronizar(_perfil("ana"))
    with pytest.raises(RegraUsuarioViolada, match="próprio"):
        repo.remover(1, por="admin", grupo_dev=DEV)
    repo.remover(ana.id, por="admin", grupo_dev=DEV)
    assert [u.login for u in repo.listar()] == ["admin"]
    with pytest.raises(AcessoRemovido):
        repo.sincronizar(_perfil("ana"))
    repo.cadastrar("ana", "usuario", (), (), por="admin")  # cadastrar de novo devolve o acesso
    assert repo.sincronizar(_perfil("ana")).ativo
    assert [e.acao for e in repo.historico()][:2] == ["cadastrou", "removeu"]


def test_sessao_aberta_para_de_valer_quando_o_acesso_e_removido(
    cliente: TestClient, repo: RepositorioUsuariosMemoria
) -> None:
    ana = cliente.post("/auth/dev-login", json={"login": "ana"}).json()
    assert cliente.get("/api/me").status_code == 200
    repo.remover(ana["id"], por="admin", grupo_dev=DEV)  # outro admin tira o acesso
    r = cliente.get("/api/me")  # mesmo cookie de antes
    assert r.status_code == 401 and "removido" in r.json()["detail"]
    assert cliente.get("/api/me").json()["detail"] == "Faça login para continuar"


def test_ultimo_admin_nao_e_removido() -> None:
    repo = RepositorioUsuariosMemoria([_admin(1, "admin"), _admin(2, "bia")])
    repo.remover(2, por="admin", grupo_dev=DEV)
    outro = RepositorioUsuariosMemoria([_admin(1, "admin")])
    outro.sincronizar(_perfil("dev", (DEV,)))  # admin pelo AD: não sai pela tela
    with pytest.raises(RegraUsuarioViolada, match="AD"):
        outro.remover(2, por="admin", grupo_dev=DEV)


def test_api_remover_usuario_e_funcoes(cliente: TestClient) -> None:
    _entrar(cliente, "admin")
    _entrar(cliente, "ana.ribeiro")
    _entrar(cliente, "admin")
    ana = next(u for u in cliente.get("/api/admin/usuarios").json() if u["login"] == "ana.ribeiro")

    r = cliente.post(
        "/api/admin/funcoes", json={"nome": "Gerência de Franquia", "membros": ["ana.ribeiro"]}
    )
    assert r.status_code == 201 and r.json()["id"] == "gerencia_de_franquia"
    assert (
        cliente.post("/api/admin/funcoes", json={"nome": "gerência de franquia"}).status_code == 409
    )
    assert cliente.post(
        "/api/admin/funcoes", json={"nome": "X", "membros": ["ninguem"]}
    ).status_code in (409, 422)
    usuarios = {u["login"]: u for u in cliente.get("/api/admin/usuarios").json()}
    assert "gerencia_de_franquia" in usuarios["ana.ribeiro"]["funcoes"]

    assert cliente.delete(f"/api/admin/usuarios/{ana['id']}").status_code == 204
    assert "ana.ribeiro" not in {u["login"] for u in cliente.get("/api/admin/usuarios").json()}
    funcao = next(
        f for f in cliente.get("/api/admin/funcoes").json() if f["id"] == "gerencia_de_franquia"
    )
    assert funcao["membros"] == []  # saiu das funções
    assert cliente.post("/auth/dev-login", json={"login": "ana.ribeiro"}).status_code == 403

    # função em uso num processo não é apagada; a que não está em uso, sim
    assert cliente.delete("/api/admin/funcoes/gerencia_regional").status_code == 409
    assert cliente.delete("/api/admin/funcoes/gerencia_de_franquia").status_code == 204


def test_log_de_acessos(cliente: TestClient) -> None:
    _entrar(cliente, "admin")
    _entrar(cliente, "ana.ribeiro")
    assert cliente.post("/auth/logout").status_code == 200
    _entrar(cliente, "admin")
    ana = next(u for u in cliente.get("/api/admin/usuarios").json() if u["login"] == "ana.ribeiro")
    assert cliente.delete(f"/api/admin/usuarios/{ana['id']}").status_code == 204
    assert cliente.post("/auth/dev-login", json={"login": "ana.ribeiro"}).status_code == 403
    log = [(a["login"], a["resultado"]) for a in cliente.get("/api/admin/acessos").json()]
    assert log[:4] == [
        ("ana.ribeiro", "barrado"),
        ("admin", "entrou"),
        ("ana.ribeiro", "saiu"),
        ("ana.ribeiro", "entrou"),
    ]
    _entrar(cliente, "carla.souza")
    assert cliente.get("/api/admin/acessos").status_code == 403


def test_subfuncoes_cadastrar_e_apagar_loja(cliente: TestClient) -> None:
    _entrar(cliente, "admin")
    url = "/api/admin/lojas"
    r = cliente.post(url, json={"nome": "alfa  outlet", "marca": "alfa"})
    assert r.status_code == 201
    loja = r.json()
    assert (loja["nome"], loja["marca"], loja["origem"]) == ("ALFA OUTLET", "Alfa", "bpm")
    assert loja["id"].startswith("BPM")  # o código é gerado sozinho
    assert cliente.post(url, json={"nome": "Alfa Outlet", "marca": "Alfa"}).status_code == 409
    # só as marcas que já existem
    assert cliente.post(url, json={"nome": "Nova", "marca": "Nova Marca"}).status_code == 409

    # quem tem a marca inteira ganha a loja nova
    novo = cliente.post(
        "/api/admin/usuarios", json={"email": "s@empresa.com", "marcas": ["Alfa"]}
    ).json()
    assert novo["total_lojas"] == len([x for x in cliente.get(url).json() if x["marca"] == "Alfa"])

    # loja escolhida como avulsa não sai; as outras saem, inclusive as do sistema (só no BPM)
    cliente.put(f"/api/admin/usuarios/{novo['id']}/subfuncao", json={"lojas": ["201"]})
    assert cliente.delete(f"{url}/201").status_code == 409
    assert cliente.delete(f"{url}/101").status_code == 204
    assert "101" not in {x["id"] for x in cliente.get(url).json()}
    assert cliente.delete(f"{url}/101").status_code == 404
    assert cliente.delete(f"{url}/{loja['id']}").status_code == 204


def test_funcao_pode_ter_subfuncao(cliente: TestClient) -> None:
    _entrar(cliente, "admin")
    r = cliente.post("/api/admin/funcoes", json={"nome": "Supervisão", "tem_subfuncao": True})
    assert r.json()["tem_subfuncao"] is True
    # editar sem dizer mantém; dizendo, troca
    url = f"/api/admin/funcoes/{r.json()['id']}"
    assert cliente.put(url, json={"nome": "Supervisão"}).json()["tem_subfuncao"] is True
    assert (
        cliente.put(url, json={"nome": "Supervisão", "tem_subfuncao": False}).json()[
            "tem_subfuncao"
        ]
        is False
    )
    assert cliente.post("/api/admin/funcoes", json={"nome": "Sem"}).json()["tem_subfuncao"] is False


def test_editar_loja(cliente: TestClient) -> None:
    _entrar(cliente, "admin")
    url = "/api/admin/lojas"
    # loja do sistema: o nome e a marca mudam só no BPM; o código fica
    r = cliente.put(f"{url}/101", json={"nome": "Loja renomeada", "marca": "Gama"})
    assert r.status_code == 200
    assert (r.json()["id"], r.json()["nome"], r.json()["marca"]) == (
        "101",
        "LOJA RENOMEADA",
        "Gama",
    )
    assert next(x for x in cliente.get(url).json() if x["id"] == "101")["marca"] == "Gama"
    # loja criada no BPM
    nova = cliente.post(url, json={"nome": "Teste", "marca": "Beta"}).json()
    assert (
        cliente.put(f"{url}/{nova['id']}", json={"nome": "Teste 2", "marca": "Beta"}).json()["nome"]
        == "TESTE 2"
    )
    # nome repetido e loja que não existe
    assert (
        cliente.put(
            f"{url}/{nova['id']}", json={"nome": "Loja renomeada", "marca": "Beta"}
        ).status_code
        == 409
    )
    assert (
        cliente.put(f"{url}/nao_existe", json={"nome": "X Y", "marca": "Beta"}).status_code == 404
    )


def test_espelhar_usuario(cliente: TestClient) -> None:
    _entrar(cliente, "admin")
    url = "/api/admin/usuarios"
    origem = cliente.post(
        url,
        json={
            "email": "origem@empresa.com",
            "funcoes": ["rh"],
            "marcas": ["Gama"],
            "lojas": ["201"],
        },
    ).json()
    alvo = cliente.post(url, json={"email": "alvo@empresa.com", "funcoes": ["compras"]}).json()

    r = cliente.post(f"{url}/{alvo['id']}/espelhar", json={"de": origem["id"]})
    assert r.status_code == 200
    copia = r.json()
    assert (copia["funcoes"], copia["marcas"], copia["lojas"]) == (["rh"], ["Gama"], ["201"])
    assert copia["perfil_marcado"] == alvo["perfil_marcado"]  # o acesso não é copiado

    assert cliente.post(f"{url}/{alvo['id']}/espelhar", json={"de": alvo["id"]}).status_code == 409
    assert cliente.post(f"{url}/{alvo['id']}/espelhar", json={"de": 9999}).status_code == 404


def test_apagar_usuario(cliente: TestClient) -> None:
    from tests.test_processos import FIN01_AVULSA, enviar

    _entrar(cliente, "admin")
    url = "/api/admin/usuarios"
    novo = cliente.post(url, json={"email": "temp@empresa.com", "funcoes": ["rh"]}).json()
    assert cliente.post(f"{url}/{novo['id']}/apagar").status_code == 204
    assert novo["login"] not in {u["login"] for u in cliente.get(url).json()}
    rh = next(f for f in cliente.get("/api/admin/funcoes").json() if f["id"] == "rh")
    assert novo["login"] not in rh["membros"]
    assert cliente.get(f"{url}/historico").json()[0]["acao"] == "apagou"
    # pode ser cadastrado de novo, do zero
    assert cliente.post(url, json={"email": "temp@empresa.com"}).status_code == 201

    # quem tem pedido só pode ter o acesso removido
    _entrar(cliente, "ana.ribeiro")
    enviar(cliente, "FIN.01", FIN01_AVULSA)
    _entrar(cliente, "admin")
    ana = next(u for u in cliente.get(url).json() if u["login"] == "ana.ribeiro")
    r = cliente.post(f"{url}/{ana['id']}/apagar")
    assert r.status_code == 409 and "Remover acesso" in r.json()["detail"]
    # nem a si mesmo
    eu = next(u for u in cliente.get(url).json() if u["login"] == "admin")
    assert cliente.post(f"{url}/{eu['id']}/apagar").status_code == 409
