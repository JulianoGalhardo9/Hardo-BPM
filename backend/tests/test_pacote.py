"""Levar processo de um ambiente para outro: exportar (homologação) e importar (produção)."""

import json
from collections.abc import Iterator
from typing import Any

import pytest
from fastapi.testclient import TestClient

from app.api import deps
from app.api.processos import get_repo_processos
from app.infra.exemplos import processos_exemplo
from app.infra.funcoes import Funcao, RepositorioFuncoesMemoria
from app.infra.processos_memoria import RepositorioProcessosMemoria
from tests.test_processos import entrar

URL = "/api/admin/construtor"


@pytest.fixture
def procs() -> RepositorioProcessosMemoria:
    return RepositorioProcessosMemoria(processos_exemplo())


@pytest.fixture
def c(cliente: TestClient, procs: RepositorioProcessosMemoria) -> Iterator[TestClient]:
    cliente.app.dependency_overrides[get_repo_processos] = lambda: procs  # type: ignore[attr-defined]
    entrar(cliente, "admin")
    yield cliente


def _exportar(c: TestClient, codigo: str = "FIN.01") -> dict[str, Any]:
    r = c.get(f"{URL}/processos/{codigo}/exportar")
    assert r.status_code == 200, r.text
    assert "attachment" in r.headers["content-disposition"]
    dados: dict[str, Any] = json.loads(r.content)
    return dados


def _outro_ambiente(c: TestClient, funcoes: list[Funcao]) -> RepositorioProcessosMemoria:
    """Simula produção: sem processos e com o próprio cadastro de funções."""
    vazio = RepositorioProcessosMemoria([])
    c.app.dependency_overrides[get_repo_processos] = lambda: vazio  # type: ignore[attr-defined]
    deps._repo_funcoes = RepositorioFuncoesMemoria(funcoes)
    return vazio


def test_exportar_leva_nome_das_funcoes_e_objetos(c: TestClient) -> None:
    pacote = _exportar(c)
    assert pacote["formato"] == "hardo-bpm-processo"
    assert pacote["origem"]["ambiente"] == "dev"
    assert pacote["origem"]["codigo"] == "FIN.01"
    assert pacote["funcoes"] == {"gerencia_regional": "Gerência Regional"}
    assert "FIN01_REGISTRA_REEMBOLSO" in pacote["objetos"]
    assert pacote["processo"]["codigo"] == "FIN.01"


def test_so_exporta_versao_publicada(c: TestClient) -> None:
    r = c.post(f"{URL}/processos", json={"codigo": "RH.07", "nome": "Novo", "area": "RH"})
    assert r.status_code == 201
    r = c.get(f"{URL}/processos/RH.07/exportar")
    assert r.status_code == 409
    assert "Publique" in r.json()["detail"]


def test_importar_em_outro_ambiente_acha_funcao_pelo_nome(c: TestClient) -> None:
    pacote = _exportar(c)
    destino = _outro_ambiente(
        c, [Funcao(id="ger_com_prod", nome="gerencia regional", membros=("ana",))]
    )

    previa = c.post(f"{URL}/importar/previa", json=pacote).json()
    assert previa["novo"] is True
    assert previa["versao_rascunho"] == 1
    assert previa["funcoes_faltando"] == []
    assert destino.rascunho("FIN.01") is None  # a prévia não grava nada

    r = c.post(f"{URL}/importar", json=pacote)
    assert r.status_code == 200, r.text
    rascunho = destino.rascunho("FIN.01")
    assert rascunho is not None
    assert destino.obter("FIN.01") is None  # só entra no ar ao publicar
    funcoes = {e.responsavel.funcao for e in rascunho.etapas if e.responsavel}
    assert funcoes == {"ger_com_prod"}
    raias = {r.responsavel.funcao for r in rascunho.raias if r.responsavel}
    assert "gerencia_regional" not in raias


def test_importar_avisa_funcao_e_objeto_que_faltam(c: TestClient) -> None:
    pacote = _exportar(c)
    pacote["processo"]["etapas"][2]["procedure"] = "FIN01_NAO_EXISTE"
    _outro_ambiente(c, [])
    previa = c.post(f"{URL}/importar/previa", json=pacote).json()
    assert previa["funcoes_faltando"] == ["Gerência Regional"]
    assert "FIN01_NAO_EXISTE" in previa["objetos_faltando"]
    assert previa["problemas"]  # a verificação também acusa


def test_importar_processo_que_ja_existe_vira_rascunho_da_proxima_versao(
    c: TestClient, procs: RepositorioProcessosMemoria
) -> None:
    pacote = _exportar(c)
    pacote["processo"]["nome"] = "Reembolso de despesas (homologado)"
    no_ar = procs.obter("FIN.01")
    assert no_ar is not None
    previa = c.post(f"{URL}/importar/previa", json=pacote).json()
    assert previa["novo"] is False
    assert previa["versao_rascunho"] == no_ar.versao + 1
    c.post(f"{URL}/importar", json=pacote)
    rascunho = procs.rascunho("FIN.01")
    assert rascunho is not None and rascunho.versao == no_ar.versao + 1
    assert procs.obter("FIN.01") == no_ar  # a versão no ar não muda


def test_arquivo_invalido(c: TestClient) -> None:
    r = c.post(f"{URL}/importar/previa", json={"qualquer": 1})
    assert r.status_code == 422
    assert "não é um processo exportado" in r.json()["detail"]
    pacote = _exportar(c)
    pacote["processo"]["codigo"] = "invalido"
    r = c.post(f"{URL}/importar", json=pacote)
    assert r.status_code == 422


def test_importar_exige_dev(cliente: TestClient) -> None:
    entrar(cliente, "joana.alves")
    assert cliente.post(f"{URL}/importar/previa", json={}).status_code == 403


def test_config_diz_o_ambiente(cliente: TestClient, cliente_producao: TestClient) -> None:
    """A faixa da tela usa isto: aparece em dev e hml, some em produção."""
    assert cliente.get("/auth/config").json()["ambiente"] == "dev"
    assert cliente_producao.get("/auth/config").json()["ambiente"] == "prod"


def test_modo_producao_e_so_leitura(c: TestClient) -> None:
    pacote = _exportar(c)
    assert c.put("/api/admin/modo", json={"modo": "prod"}).status_code == 200

    r = c.post(f"{URL}/processos", json={"codigo": "RH.09", "nome": "Teste", "area": "RH"})
    assert r.status_code == 409
    assert "homologação" in r.json()["detail"]
    rascunho = c.get(f"{URL}/processos/FIN.01/rascunho").json()["processo"]
    assert c.put(f"{URL}/processos/FIN.01/rascunho", json=rascunho).status_code == 409
    assert c.post(f"{URL}/processos/FIN.01/versoes/1/restaurar").status_code == 409

    # nem publica em homologação: os processos chegam com a aprovação de 2 admins
    assert c.post(f"{URL}/importar", json=pacote).status_code == 200
    assert c.post(f"{URL}/processos/FIN.01/homologacao").status_code == 409
    assert c.get(f"{URL}/processos/FIN.01/exportar").status_code == 200

    assert c.put("/api/admin/modo", json={"modo": "dev"}).status_code == 200
    assert c.put(f"{URL}/processos/FIN.01/rascunho", json=rascunho).status_code == 200
