"""Fontes de dados: integração HTTP e SQL Server (com conexões falsas) e a tela dos admins."""

import json
import sqlite3
from collections.abc import Iterator
from dataclasses import replace
from pathlib import Path
from typing import Any

import httpx
import pytest
from fastapi.testclient import TestClient
from sqlalchemy import create_engine

from app.api import processos
from app.catalogo.banco import (
    ErroDaIntegracao,
    ExecutorBanco,
    NomeInvalido,
    montar_url,
    partes,
    url_da_variavel,
)
from app.catalogo.catalogo import Catalogo
from app.catalogo.fontes import MASCARA, ObjetoCatalogo
from app.catalogo.http import ExecutorHttp
from app.config import Settings

# ---------- bancos de dados ----------

PROC = ObjetoCatalogo(
    nome="dbo.FIN01_REGISTRA",
    origem="sql",
    tipo="acao",
    parametros=("@protocolo", "@itens"),
    nome_banco="dbo.FIN01_REGISTRA",
)


def test_nomes_sempre_conferidos() -> None:
    assert partes("FIN01_X") == (None, "FIN01_X")
    assert partes("rh.Lista") == ("rh", "Lista")
    for ruim in ("x; DROP TABLE y", "a.b.c", "x]--", "", "nome com espaço"):
        with pytest.raises(NomeInvalido):
            partes(ruim)


def _sql_gerado(url: str, monkeypatch: pytest.MonkeyPatch) -> tuple[ExecutorBanco, list[Any]]:
    """Executor de um banco qualquer, guardando o SQL em vez de executar (motor de mentira)."""
    ex = ExecutorBanco(url, 60, motor=create_engine("sqlite://"))
    enviados: list[Any] = []

    def guardar(sql: str, valores: dict[str, Any]) -> list[Any]:
        enviados.append((sql, valores))
        return []

    monkeypatch.setattr(ex, "_rodar", guardar)
    return ex, enviados


def test_procedure_e_funcao_do_jeito_de_cada_banco(monkeypatch: pytest.MonkeyPatch) -> None:
    params = {"@protocolo": "510001", "@itens": [{"a": 1}], "@outro": "x"}
    ex, enviados = _sql_gerado("mssql+pyodbc://u:s@h/db", monkeypatch)
    ex.executar(PROC, params)
    assert enviados[-1] == (
        'SET NOCOUNT ON; EXEC dbo."FIN01_REGISTRA" @protocolo = :p0, @itens = :p1',
        {"p0": "510001", "p1": json.dumps([{"a": 1}])},  # @outro não é da procedure: não vai
    )
    for url in ("mysql+pymysql://u:s@h/db", "postgresql+psycopg://u:s@h/db"):
        ex, enviados = _sql_gerado(url, monkeypatch)
        ex.executar(PROC, {"@itens": []})  # posicional; o que faltar vai como NULL
        assert enviados[-1] == ('CALL dbo."FIN01_REGISTRA"(:p0, :p1)', {"p0": None, "p1": "[]"})
    fn = ObjetoCatalogo(
        nome="erp.public.total", origem="sql", tipo="consulta", objeto="funcao",
        parametros=("@cliente",), nome_banco="public.total", escalar=True,
    )  # fmt: skip
    ex, enviados = _sql_gerado("oracle+oracledb://u:s@h/?service_name=x", monkeypatch)
    ex.funcao(fn, {"@cliente": 7})
    assert enviados[-1] == ("SELECT public.total(:p0) AS valor FROM dual", {"p0": 7})
    ex, enviados = _sql_gerado("postgresql+psycopg://u:s@h/db", monkeypatch)
    ex.funcao(replace(fn, escalar=False), {"@cliente": 7})
    assert enviados[-1] == ("SELECT * FROM public.total(:p0)", {"p0": 7})


def test_variavel_antiga_do_sql_server_continua_valendo() -> None:
    url = url_da_variavel("DRIVER={ODBC Driver 18 for SQL Server};SERVER=srv;DATABASE=db")
    assert url.drivername == "mssql+pyodbc" and "odbc_connect" in url.query
    assert url_da_variavel("postgresql+psycopg://u:s@h/db").drivername == "postgresql+psycopg"


def test_url_montada_pelos_campos_da_tela() -> None:
    url = montar_url("postgresql", "db.empresa", None, "erp", "leitor", "s3nh@:/", {})
    assert (url.drivername, url.host, url.port, url.database) == (
        "postgresql+psycopg", "db.empresa", 5432, "erp"
    )  # fmt: skip
    assert url.password == "s3nh@:/"  # caracteres especiais sem quebrar a URL
    assert montar_url("mssql", "srv", None, "db", "u", "s").query["driver"] == (
        "ODBC Driver 18 for SQL Server"
    )
    with pytest.raises(ValueError):
        montar_url("access", "", None, "", "", "")


@pytest.fixture
def banco_sqlite(tmp_path: Path) -> Path:
    """Um banco SQLite da "empresa", de verdade, com uma tabela e uma view."""
    arquivo = tmp_path / "empresa.db"
    con = sqlite3.connect(arquivo)
    con.executescript(
        "CREATE TABLE clientes (id INTEGER PRIMARY KEY, nome TEXT, cidade TEXT);"
        "INSERT INTO clientes VALUES (1, 'Ana', 'Recife'), (2, 'Bruno', 'Natal'),"
        " (3, 'Carla', 'Recife');"
        "CREATE VIEW clientes_recife AS SELECT id, nome FROM clientes WHERE cidade = 'Recife';"
        'CREATE TABLE "com espaço" (x INTEGER);'
    )
    con.commit()
    con.close()
    return arquivo


# ---------- HTTP (transporte falso) ----------


def _http(resposta: httpx.Response, pedidos: list[httpx.Request]) -> ExecutorHttp:
    def responder(req: httpx.Request) -> httpx.Response:
        pedidos.append(req)
        return resposta

    return ExecutorHttp(60, cliente=httpx.Client(transport=httpx.MockTransport(responder)))


API = ObjetoCatalogo(
    nome="erp.colaboradores",
    origem="http",
    tipo="lista",
    parametros=("@filial",),
    colunas=("id", "rotulo"),
    url="https://erp.exemplo.com/api/colaboradores",
    cabecalhos={"Authorization": "Bearer segredo"},
    caminho_resposta="dados",
)


def test_http_post_com_json_cabecalhos_e_caminho_da_resposta() -> None:
    pedidos: list[httpx.Request] = []
    corpo = {"dados": [{"id": "C1", "rotulo": "Ana"}, "solto"]}
    http = _http(httpx.Response(200, json=corpo), pedidos)
    linhas = http.chamar(API, {"@filial": "101", "@chave_execucao": "510001:x:1", "@nao": 1})
    assert linhas == [{"id": "C1", "rotulo": "Ana"}, {"valor": "solto"}]
    req = pedidos[0]
    assert json.loads(req.content) == {"filial": "101"}
    assert req.headers["Authorization"] == "Bearer segredo"
    assert req.headers["Idempotency-Key"] == "510001:x:1"


def test_http_get_e_erros() -> None:
    pedidos: list[httpx.Request] = []
    get = ObjetoCatalogo(**{**API.__dict__, "metodo": "GET", "caminho_resposta": ""})
    _http(httpx.Response(200, json={"id": 1}), pedidos).chamar(get, {"@filial": "101"})
    assert pedidos[0].url.params["filial"] == "101"
    with pytest.raises(ErroDaIntegracao, match="HTTP 500"):
        _http(httpx.Response(500, text="falhou"), []).chamar(API, {})
    with pytest.raises(ErroDaIntegracao, match="não é JSON"):
        _http(httpx.Response(200, text="<html>"), []).chamar(API, {})
    with pytest.raises(ErroDaIntegracao, match="dados"):
        _http(httpx.Response(200, json={"outra": []}), []).chamar(API, {})


# ---------- catálogo ----------


def test_catalogo_sem_exemplos_so_tem_o_que_o_admin_liberou() -> None:
    cat = Catalogo(Settings(_env_file=None), com_exemplos=False)
    assert cat.procedures() == [] and cat.listar_lojas() == []
    pedidos: list[httpx.Request] = []
    cat.http = _http(httpx.Response(200, json={"dados": [{"id": "1"}]}), pedidos)
    cat.fontes.gravar(API, "admin")
    assert [p.nome for p in cat.procedures()] == ["erp.colaboradores"]
    assert cat.listar("erp.colaboradores", {"@filial": "101"}) == [{"id": "1"}]
    assert cat.ler("erp.colaboradores", "proc", {"@filial": "101"}) == [{"id": "1"}]


def test_banco_sem_conexao_configurada() -> None:
    cat = Catalogo(Settings(_env_file=None), com_exemplos=False)
    cat.fontes.gravar(PROC, "admin")
    with pytest.raises(Exception, match="não está configurada"):
        cat.executar("dbo.FIN01_REGISTRA", {"@protocolo": "1"})


# ---------- tela Fontes de dados ----------


@pytest.fixture
def admin(cliente: TestClient) -> Iterator[TestClient]:
    cliente.post("/auth/dev-login", json={"login": "admin"})
    yield cliente


def test_cadastrar_http_mascara_o_segredo_e_testa(admin: TestClient) -> None:
    pedidos: list[httpx.Request] = []
    processos._catalogo.http = _http(
        httpx.Response(200, json={"dados": [{"id": "C1", "rotulo": "Ana"}]}), pedidos
    )
    nova = {
        "nome": "erp.colaboradores",
        "tipo": "lista",
        "metodo": "POST",
        "url": "https://erp.exemplo.com/api/colaboradores",
        "cabecalhos": {"Authorization": "Bearer segredo"},
        "parametros": ["filial"],
        "colunas": ["id", "rotulo"],
        "caminho_resposta": "dados",
    }
    r = admin.put("/api/admin/fontes/http", json=nova)
    assert r.status_code == 200, r.text
    assert r.json()["cabecalhos"] == {"Authorization": MASCARA}
    assert r.json()["parametros"] == ["@filial"]
    # editar devolvendo a máscara mantém o segredo guardado
    admin.put("/api/admin/fontes/http", json={**nova, "cabecalhos": {"Authorization": MASCARA}})
    guardado = processos._catalogo.fontes.obter("erp.colaboradores")
    assert guardado is not None and guardado.cabecalhos == {"Authorization": "Bearer segredo"}

    t = admin.post("/api/admin/fontes/erp.colaboradores/testar", json={"parametros": {"filial": 1}})
    assert t.json() == {"linhas": [{"id": "C1", "rotulo": "Ana"}], "total": 1}
    fontes = admin.get("/api/admin/fontes").json()
    assert fontes["conexoes"] == []  # nenhuma conexão de banco cadastrada
    origens = {o["nome"]: o["origem"] for o in fontes["objetos"]}
    assert origens["erp.colaboradores"] == "http" and origens["TI01_LISTA_FILIAIS"] == "exemplo"


def test_acao_nao_e_testada_pela_tela(admin: TestClient) -> None:
    r = admin.post("/api/admin/fontes/FIN01_REGISTRA_REEMBOLSO/testar", json={})
    assert r.status_code == 409


def test_fonte_em_uso_nao_e_desligada_nem_apagada(admin: TestClient) -> None:
    proc = ObjetoCatalogo(
        nome="FIN01_REGISTRA_REEMBOLSO", origem="http", tipo="acao", url="https://x.exemplo.com"
    )
    processos._catalogo.fontes.gravar(proc, "admin")  # substitui o exemplo usado pelo FIN.01
    r = admin.patch("/api/admin/fontes/FIN01_REGISTRA_REEMBOLSO", json={"habilitado": False})
    assert r.status_code == 409 and "FIN.01" in r.json()["detail"]
    assert admin.delete("/api/admin/fontes/FIN01_REGISTRA_REEMBOLSO").status_code == 409


def test_banco_de_verdade_do_cadastro_ate_o_formulario(
    admin: TestClient, banco_sqlite: Path
) -> None:
    url = "/api/admin/fontes"
    conexao = {"nome": "crm", "tipo": "sqlite", "banco": str(banco_sqlite)}
    assert admin.put(f"{url}/conexoes", json={**conexao, "nome": "CRM ruim!"}).status_code == 422
    r = admin.put(f"{url}/conexoes", json=conexao)
    assert r.status_code == 200 and r.json()["tipo_nome"] == "SQLite (arquivo)"
    assert admin.post(f"{url}/conexoes/testar?conexao=crm").json() == {"resultado": "Conectou."}

    achados = {d["nome"]: d for d in admin.get(f"{url}/sql/descobrir?conexao=crm").json()}
    assert set(achados) == {"clientes", "clientes_recife"}  # o nome com espaço fica de fora
    assert achados["clientes"]["colunas"] == ["id", "nome", "cidade"]
    assert achados["clientes_recife"]["objeto"] == "view"

    acao = {"nome": "clientes", "conexao": "crm", "tipo": "acao"}
    assert admin.post(f"{url}/sql", json=acao).status_code == 422  # tabela não é ação
    r = admin.post(f"{url}/sql", json={**acao, "tipo": "lista"})
    assert r.status_code == 201 and r.json()["nome"] == "crm.clientes"
    assert r.json()["conexao"] == "crm"

    t = admin.post(f"{url}/crm.clientes/testar", json={}).json()
    assert t["total"] == 3 and t["linhas"][0] == {"id": 1, "nome": "Ana", "cidade": "Recife"}
    filtrado = processos._catalogo.ler("crm.clientes", "tabela", {}, [("cidade", "=", "Natal")])
    assert filtrado == [{"id": 2, "nome": "Bruno", "cidade": "Natal"}]
    contem = processos._catalogo.ler("crm.clientes", "tabela", {}, [("nome", "contem", "ar")])
    assert [x["nome"] for x in contem] == ["Carla"]
    with pytest.raises(NomeInvalido):  # coluna que o objeto não tem
        processos._catalogo._banco(processos._catalogo.fontes.obter("crm.clientes")).selecionar(  # type: ignore[arg-type]
            processos._catalogo.fontes.obter("crm.clientes"),  # type: ignore[arg-type]
            [("cidade; DROP TABLE clientes", "=", "x")],
        )

    # conexão com objetos liberados não sai; a senha nunca volta para a tela
    assert admin.delete(f"{url}/conexoes/crm").status_code == 409
    lista = admin.get(url).json()
    assert [c["nome"] for c in lista["conexoes"]] == ["crm"]
    assert {t["id"] for t in lista["tipos_banco"]} == {
        "postgresql", "mysql", "mssql", "oracle", "sqlite"
    }  # fmt: skip


def test_senha_da_conexao_fica_guardada_e_mascarada(admin: TestClient) -> None:
    url = "/api/admin/fontes/conexoes"
    erp = {
        "nome": "erp", "tipo": "postgresql", "servidor": "db.empresa", "banco": "erp",
        "usuario": "leitor", "senha": "segredo-do-banco",
    }  # fmt: skip
    assert admin.put(url, json={**erp, "servidor": ""}).status_code == 422
    r = admin.put(url, json=erp)
    assert r.json()["senha"] == MASCARA and "segredo" not in r.text
    admin.put(url, json={**erp, "senha": MASCARA, "porta": 6432})  # editar sem redigitar
    guardada = processos._catalogo.fontes.conexao("erp")
    assert guardada is not None and guardada.senha == "segredo-do-banco"
    assert guardada.porta == 6432
    assert admin.delete(f"{url}/erp").status_code == 204


def test_conexao_que_nao_conecta(admin: TestClient, tmp_path: Path) -> None:
    url = "/api/admin/fontes/conexoes"
    pasta = tmp_path / "nao-existe" / "x.db"
    admin.put(url, json={"nome": "ruim", "tipo": "sqlite", "banco": str(pasta)})
    r = admin.post(f"{url}/testar?conexao=ruim")
    assert r.status_code == 502 and "Não conectou" in r.json()["detail"]
    assert admin.post(f"{url}/testar?conexao=nao_cadastrada").status_code == 404


def test_so_admin_mexe_nas_fontes(cliente: TestClient) -> None:
    cliente.post("/auth/dev-login", json={"login": "ana.ribeiro"})
    assert cliente.get("/api/admin/fontes").status_code == 403
