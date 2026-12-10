"""Fontes de dados: integração HTTP e SQL Server (com conexões falsas) e a tela dos admins."""

import json
from collections.abc import Iterator
from typing import Any

import httpx
import pytest
from fastapi.testclient import TestClient

from app.api import processos
from app.catalogo.catalogo import Catalogo
from app.catalogo.fontes import MASCARA, ObjetoCatalogo
from app.catalogo.http import ExecutorHttp
from app.catalogo.sql import Descoberto, ErroDaIntegracao, ExecutorSql, NomeInvalido, citar
from app.config import Settings

# ---------- SQL Server (conexão falsa: guarda o que seria executado) ----------


class _Cursor:
    def __init__(self, con: "_Conexao") -> None:
        self.con = con
        self.description: list[tuple[str]] | None = None
        self._linhas: list[tuple[Any, ...]] = []

    def execute(self, texto: str, *valores: Any) -> "_Cursor":
        self.con.executados.append((texto, list(valores)))
        if self.con.erro:
            raise RuntimeError(self.con.erro)
        self.description = [("id",), ("rotulo",)]
        self._linhas = [(1, "Um"), (2, "Dois")]
        return self

    def nextset(self) -> bool:
        return False

    def fetchmany(self, _n: int) -> list[tuple[Any, ...]]:
        return self._linhas

    def fetchall(self) -> list[tuple[Any, ...]]:
        return self._linhas


class _Conexao:
    def __init__(self, erro: str | None = None) -> None:
        self.executados: list[tuple[str, list[Any]]] = []
        self.erro = erro

    def cursor(self) -> _Cursor:
        return _Cursor(self)

    def commit(self) -> None:
        self.executados.append(("COMMIT", []))

    def __enter__(self) -> "_Conexao":
        return self

    def __exit__(self, *_: Any) -> None:
        return None


PROC = ObjetoCatalogo(
    nome="dbo.FIN01_REGISTRA", origem="sql", tipo="acao", parametros=("@protocolo", "@itens")
)
VIEW = ObjetoCatalogo(
    nome="dbo.VW_LOJAS", origem="sql", tipo="lista", objeto="view", colunas=("id", "rotulo")
)


def test_nomes_sempre_conferidos_e_entre_colchetes() -> None:
    assert citar("FIN01_X") == "[dbo].[FIN01_X]"
    assert citar("rh.Lista") == "[rh].[Lista]"
    for ruim in ("x; DROP TABLE y", "a.b.c", "x]--", ""):
        with pytest.raises(NomeInvalido):
            citar(ruim)


def test_procedure_com_parametros_e_itens_em_json() -> None:
    con = _Conexao()
    sql = ExecutorSql("", 60, conectar=lambda: con)
    linhas = sql.executar(PROC, {"@protocolo": "510001", "@itens": [{"a": 1}], "@outro": "x"})
    texto, valores = con.executados[0]
    assert texto == "SET NOCOUNT ON; EXEC [dbo].[FIN01_REGISTRA] @protocolo = ?, @itens = ?"
    assert valores == ["510001", json.dumps([{"a": 1}])]  # @outro não é da procedure: não vai
    assert linhas == [{"id": 1, "rotulo": "Um"}, {"id": 2, "rotulo": "Dois"}]


def test_view_com_filtros_so_em_colunas_conhecidas() -> None:
    con = _Conexao()
    sql = ExecutorSql("", 60, conectar=lambda: con)
    sql.selecionar(VIEW, [("id", "=", "101"), ("rotulo", "contem", "centro")])
    texto, valores = con.executados[0]
    assert texto == "SELECT TOP (500) * FROM [dbo].[VW_LOJAS] WHERE [id] = ? AND [rotulo] LIKE ?"
    assert valores == ["101", "%centro%"]
    with pytest.raises(NomeInvalido):
        sql.selecionar(VIEW, [("id] = 1 OR [x", "=", "1")])


def test_erro_do_banco_vira_erro_da_integracao() -> None:
    sql = ExecutorSql("", 60, conectar=lambda: _Conexao(erro="Msg 50000: recusado"))
    with pytest.raises(ErroDaIntegracao, match="recusado"):
        sql.executar(PROC, {"@protocolo": "1"})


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


def test_procedure_do_banco_sem_integracao_configurada() -> None:
    cat = Catalogo(Settings(_env_file=None), com_exemplos=False)
    cat.fontes.gravar(PROC, "admin")
    with pytest.raises(Exception, match="SQL Server"):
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
    assert fontes["sql_configurado"] is False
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


def test_sql_sem_integracao_e_com_integracao(admin: TestClient) -> None:
    r = admin.get("/api/admin/fontes/sql/descobrir")
    assert r.status_code == 409 and "BPM_INTEGRACAO_SQL" in r.json()["detail"]

    class _Falso(ExecutorSql):
        def descobrir(self) -> list[Descoberto]:
            return [Descoberto("dbo.VW_LOJAS", "view", (), ("id", "rotulo"))]

    processos._catalogo.sql = _Falso("", 60, conectar=lambda: _Conexao())
    achados = admin.get("/api/admin/fontes/sql/descobrir").json()
    assert achados == [
        {
            "nome": "dbo.VW_LOJAS",
            "objeto": "view",
            "parametros": [],
            "colunas": ["id", "rotulo"],
            "liberado": False,
        }
    ]
    acao = {"nome": "dbo.VW_LOJAS", "tipo": "acao"}
    assert admin.post("/api/admin/fontes/sql", json=acao).status_code == 422
    r = admin.post("/api/admin/fontes/sql", json={"nome": "dbo.VW_LOJAS", "tipo": "lista"})
    assert r.status_code == 201 and r.json()["colunas"] == ["id", "rotulo"]
    assert (
        admin.post("/api/admin/fontes/sql", json={"nome": "dbo.NAO", "tipo": "lista"}).status_code
        == 404
    )
    t = admin.post("/api/admin/fontes/dbo.VW_LOJAS/testar", json={})
    assert t.json()["total"] == 2


def test_so_admin_mexe_nas_fontes(cliente: TestClient) -> None:
    cliente.post("/auth/dev-login", json={"login": "ana.ribeiro"})
    assert cliente.get("/api/admin/fontes").status_code == 403
