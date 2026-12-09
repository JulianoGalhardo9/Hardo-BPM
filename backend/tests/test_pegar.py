"""Tarefa de função com várias pessoas: pegar para mim, devolver e liberar (admin)."""

from collections.abc import Iterator
from typing import Any

import pytest
from fastapi.testclient import TestClient

from app.api import deps
from app.api.processos import get_repo_processos
from app.infra.exemplos import processos_exemplo, usuarios_exemplo
from app.infra.funcoes import Funcao, RepositorioFuncoesMemoria
from app.infra.processos_memoria import RepositorioProcessosMemoria
from app.infra.usuarios import RepositorioUsuariosMemoria
from tests.test_processos import FIN01_AVULSA, entrar, enviar


@pytest.fixture
def repo() -> RepositorioUsuariosMemoria:
    return RepositorioUsuariosMemoria(usuarios_exemplo())


@pytest.fixture
def c(cliente: TestClient) -> Iterator[TestClient]:
    procs = RepositorioProcessosMemoria(processos_exemplo())
    cliente.app.dependency_overrides[get_repo_processos] = lambda: procs  # type: ignore[attr-defined]
    # a Gerência Regional com duas pessoas: a aprovação do FIN.01 cai para as duas
    deps._repo_funcoes = RepositorioFuncoesMemoria(
        [
            Funcao(
                id="gerencia_regional",
                nome="Gerência Regional",
                membros=("bruno.costa", "carla.souza"),
                tem_subfuncao=True,
            )
        ]
    )
    entrar(cliente, "ana.ribeiro")
    yield cliente


def _tarefa(c: TestClient, protocolo: str) -> dict[str, Any]:
    t: dict[str, Any] = c.get(f"/api/pedidos/{protocolo}").json()["minha_tarefa"]
    return t


def _pendencia(c: TestClient, protocolo: str) -> dict[str, Any]:
    return next(t for t in c.get("/api/tarefas/minhas").json() if t["protocolo"] == protocolo)


def test_pegar_para_mim_e_as_outras_veem_quem_pegou(c: TestClient) -> None:
    protocolo = enviar(c, "FIN.01", FIN01_AVULSA)

    entrar(c, "carla.souza")
    t = _tarefa(c, protocolo)
    assert t["compartilhada"] is True and t["pegada_por"] is None
    # sem pegar, não decide
    r = c.post(
        f"/api/tarefas/{t['id']}/decisao", json={"decisao": "aprovado", "versao": t["versao"]}
    )
    assert r.status_code == 422
    assert "Pegue a tarefa" in r.json()["detail"]

    entrar(c, "bruno.costa")
    r = c.post(f"/api/tarefas/{t['id']}/pegar", json={"versao": t["versao"]})
    assert r.status_code == 200
    assert r.json()["minha_tarefa"]["pegada_por_mim"] is True
    assert "com Bruno Costa" in r.json()["situacao"]

    # a Carla continua vendo, mas com quem pegou, e não pode pegar nem decidir
    entrar(c, "carla.souza")
    p = _pendencia(c, protocolo)
    assert p["pegada_por"] == "Bruno Costa" and p["pegada_por_mim"] is False
    t2 = _tarefa(c, protocolo)
    r = c.post(f"/api/tarefas/{t2['id']}/pegar", json={"versao": t2["versao"]})
    assert r.status_code == 409
    assert r.json()["detail"] == "Bruno Costa já pegou esta tarefa."
    r = c.post(
        f"/api/tarefas/{t2['id']}/decisao", json={"decisao": "aprovado", "versao": t2["versao"]}
    )
    assert r.status_code == 409
    # nem devolver a tarefa de outra pessoa
    r = c.post(f"/api/tarefas/{t2['id']}/devolver", json={"versao": t2["versao"]})
    assert r.status_code == 409

    # quem pegou decide
    entrar(c, "bruno.costa")
    t3 = _tarefa(c, protocolo)
    r = c.post(
        f"/api/tarefas/{t3['id']}/decisao", json={"decisao": "aprovado", "versao": t3["versao"]}
    )
    assert r.status_code == 200
    assert r.json()["status"] == "concluida"
    titulos = [e["titulo"] for e in r.json()["eventos"]]
    assert any("pegou para si" in x for x in titulos)


def test_abandonar_volta_para_a_funcao_e_avisa(c: TestClient) -> None:
    protocolo = enviar(c, "FIN.01", FIN01_AVULSA)
    entrar(c, "bruno.costa")
    t = _tarefa(c, protocolo)
    t = c.post(f"/api/tarefas/{t['id']}/pegar", json={"versao": t["versao"]}).json()["minha_tarefa"]
    r = c.post(f"/api/tarefas/{t['id']}/devolver", json={"versao": t["versao"]})
    assert r.status_code == 200
    assert r.json()["minha_tarefa"]["pegada_por"] is None

    entrar(c, "carla.souza")
    avisos = c.get("/api/avisos").json()["avisos"]
    assert any(a["titulo"].startswith("Tarefa disponível") for a in avisos)
    t = _tarefa(c, protocolo)
    assert c.post(f"/api/tarefas/{t['id']}/pegar", json={"versao": t["versao"]}).status_code == 200


def test_pegar_com_versao_antiga_diz_quem_pegou(c: TestClient) -> None:
    """Duas pessoas clicam quase juntas: a segunda recebe quem pegou."""
    protocolo = enviar(c, "FIN.01", FIN01_AVULSA)
    entrar(c, "carla.souza")
    lida = _tarefa(c, protocolo)
    entrar(c, "bruno.costa")
    c.post(f"/api/tarefas/{lida['id']}/pegar", json={"versao": lida["versao"]})
    entrar(c, "carla.souza")
    r = c.post(f"/api/tarefas/{lida['id']}/pegar", json={"versao": lida["versao"]})
    assert r.status_code == 409
    assert "Bruno Costa já pegou" in r.json()["detail"]


def test_admin_libera_tarefa_de_outra_pessoa(c: TestClient) -> None:
    protocolo = enviar(c, "FIN.01", FIN01_AVULSA)
    entrar(c, "bruno.costa")
    t = _tarefa(c, protocolo)
    c.post(f"/api/tarefas/{t['id']}/pegar", json={"versao": t["versao"]})

    entrar(c, "admin")
    pedido = c.get(f"/api/pedidos/{protocolo}").json()
    liberar = pedido["liberar"]
    assert liberar["pegada_por"] == "Bruno Costa"
    r = c.post(f"/api/tarefas/{liberar['id']}/devolver", json={"versao": liberar["versao"]})
    assert r.status_code == 200
    assert r.json()["liberar"] is None
    # o Bruno é avisado de que não está mais com ela
    entrar(c, "bruno.costa")
    assert any(
        a["titulo"].startswith("Tarefa disponível") for a in c.get("/api/avisos").json()["avisos"]
    )


def test_tarefa_de_uma_pessoa_so_nao_precisa_pegar(c: TestClient) -> None:
    deps._repo_funcoes = RepositorioFuncoesMemoria(
        [Funcao(id="gerencia_regional", nome="Gerência Regional", membros=("bruno.costa",))]
    )
    protocolo = enviar(c, "FIN.01", FIN01_AVULSA)
    entrar(c, "bruno.costa")
    t = _tarefa(c, protocolo)
    assert t["compartilhada"] is False
    r = c.post(
        f"/api/tarefas/{t['id']}/decisao", json={"decisao": "aprovado", "versao": t["versao"]}
    )
    assert r.status_code == 200
