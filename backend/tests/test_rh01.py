"""RH.01 (desligamento): dois inícios, campos por etapa, prazo vencido, laço de correção e a
etapa que abre outro processo."""

from collections.abc import Iterator
from datetime import date, timedelta
from typing import Any

import pytest
from fastapi.testclient import TestClient

from app.api.processos import get_repo_processos
from app.infra.exemplos import processos_exemplo, usuarios_exemplo
from app.infra.processos_memoria import RepositorioProcessosMemoria
from app.infra.usuarios import RepositorioUsuariosMemoria
from tests.test_processos import entrar

HOJE = date.today()
ANEXO = [{"id": "a1", "nome": "carta.pdf", "tamanho": 10, "tipo": "application/pdf"}]

# quem sai não é gerente, foi demitido, não precisa de substituto
COLABORADOR_DEMITIDO: dict[str, Any] = {
    "filial": "101",
    "funcionario": "200102",
    "forma_desligamento": "FD",
    "data_desligamento": HOJE.isoformat(),
    "motivo": "Baixa Performance",
    "solicita_substituicao": "N",
}


@pytest.fixture
def repo() -> RepositorioUsuariosMemoria:
    return RepositorioUsuariosMemoria(usuarios_exemplo())


@pytest.fixture
def procs() -> RepositorioProcessosMemoria:
    return RepositorioProcessosMemoria(processos_exemplo())


@pytest.fixture
def c(cliente: TestClient, procs: RepositorioProcessosMemoria) -> Iterator[TestClient]:
    cliente.app.dependency_overrides[get_repo_processos] = lambda: procs  # type: ignore[attr-defined]
    entrar(cliente, "ana.ribeiro")
    yield cliente


def _campos(form: dict[str, Any]) -> dict[str, Any]:
    return {x["id"]: x for p in form["passos"] for s in p["secoes"] for x in s["campos"]}


def _enviar(c: TestClient, respostas: dict[str, Any], inicio: str | None = None) -> str:
    r = c.post("/api/processos/RH.01/solicitacoes", json={"respostas": respostas, "inicio": inicio})
    assert r.status_code == 201, r.text
    return str(r.json()["protocolo"])


def _decidir(
    c: TestClient,
    login: str,
    protocolo: str,
    decisao: str,
    dados: dict[str, Any] | None = None,
    observacao: str | None = None,
) -> Any:
    entrar(c, login)
    t = c.get(f"/api/pedidos/{protocolo}").json()["minha_tarefa"]
    assert t is not None, f"{login} não tem a tarefa"
    return c.post(
        f"/api/tarefas/{t['id']}/decisao",
        json={
            "decisao": decisao,
            "versao": t["versao"],
            "dados": dados or {},
            "observacao": observacao,
        },
    )


def _etapa_atual(procs: RepositorioProcessosMemoria, protocolo: str) -> str | None:
    inst = procs.instancia(protocolo)
    assert inst is not None
    return inst.etapa_atual


def test_inicios_por_funcao_e_formulario_de_cada_um(c: TestClient) -> None:
    # a gerente de loja só abre pelo início da loja; a carta assinada é dela
    p = c.get("/api/processos/RH.01").json()
    assert [i["id"] for i in p["inicios"]] == ["inicio_loja"]
    campos = {
        x["id"]: x for ps in p["formulario"]["passos"] for s in ps["secoes"] for x in s["campos"]
    }
    assert campos["carta_demissao_assinada"]["obrigatorio"] is True
    # a parte das outras pessoas não aparece na abertura
    assert "autoriza_substituicao" not in campos and "trct" not in campos

    entrar(c, "eva.martins")
    p = c.get("/api/processos/RH.01?inicio=inicio_supervisao").json()
    assert [i["id"] for i in p["inicios"]] == ["inicio_supervisao"]
    campos = _campos(p["formulario"])
    assert "carta_demissao_assinada" not in campos
    # a supervisora não abre pelo início da loja
    r = c.post(
        "/api/processos/RH.01/solicitacoes",
        json={"respostas": COLABORADOR_DEMITIDO, "inicio": "inicio_loja"},
    )
    assert r.status_code == 403


def test_lista_de_filiais_so_as_da_pessoa_e_cargo_de_gerencia(c: TestClient) -> None:
    filiais = c.get("/api/processos/RH.01/campos/filial/opcoes").json()
    assert [f["valor"] for f in filiais] == ["101", "102"]
    protocolo = _enviar(c, {**COLABORADOR_DEMITIDO, "funcionario": "200101"})  # gerente
    pedido = c.get(f"/api/pedidos/{protocolo}").json()
    dados = {x["rotulo"]: x["valor"] for p in pedido["dados"] for x in p["campos"]}
    assert dados["Funcionário - Cargo"] == "GERENTE LOJA"
    assert dados["Cargo de gerência?"] == "Sim"


def test_data_fora_do_limite(c: TestClient) -> None:
    longe = (HOJE + timedelta(days=31)).isoformat()
    r = c.post(
        "/api/processos/RH.01/solicitacoes",
        json={"respostas": {**COLABORADOR_DEMITIDO, "data_desligamento": longe}},
    )
    assert r.status_code == 422
    assert "data_desligamento" in r.json()["detail"]["campos"]


def test_caminho_completo_com_campos_por_etapa_e_laco(
    c: TestClient, procs: RepositorioProcessosMemoria
) -> None:
    protocolo = _enviar(c, COLABORADOR_DEMITIDO)
    assert _etapa_atual(procs, protocolo) == "ger_aprovar"

    # a aprovação pede "autoriza a substituição?": sem ela não aprova
    r = _decidir(c, "bruno.costa", protocolo, "aprovado")
    assert r.status_code == 422 and "autoriza_substituicao" in r.json()["detail"]["campos"]
    t = c.get(f"/api/pedidos/{protocolo}").json()["minha_tarefa"]
    assert [
        x["id"] for p in t["formulario"]["passos"] for s in p["secoes"] for x in s["campos"]
    ] == ["autoriza_substituicao"]
    # campo de outra etapa enviado junto é ignorado
    r = _decidir(
        c, "bruno.costa", protocolo, "aprovado", {"autoriza_substituicao": "N", "trct": ANEXO}
    )
    assert r.status_code == 200, r.text
    inst = procs.instancia(protocolo)
    assert inst is not None
    assert inst.dados["autoriza_substituicao"] == "N" and "trct" not in inst.dados
    # não é gerente: a supervisão autoriza (depois do aviso por e-mail)
    assert _etapa_atual(procs, protocolo) == "supervisao_autorizar"
    assert _decidir(c, "eva.martins", protocolo, "aprovado").status_code == 200

    # RH anexa o aviso; a loja devolve assinado
    dados_aviso = {"aviso_desligamento": ANEXO, "checklist_aviso": ["Datas conferidas"]}
    assert _decidir(c, "gabriela.rocha", protocolo, "aprovado", dados_aviso).status_code == 200
    assert _etapa_atual(procs, protocolo) == "loja_preencher_aviso"
    dados_loja = {"aviso_assinado": ANEXO, "espelho_ponto": ANEXO}
    assert _decidir(c, "ana.ribeiro", protocolo, "concluido", dados_loja).status_code == 200

    # rescisão; sem vaga externa, vai para a homologação da loja
    rescisao = {"trct": ANEXO, "extrato_fgts": ANEXO}
    assert _decidir(c, "gabriela.rocha", protocolo, "aprovado", rescisao).status_code == 200
    assert _etapa_atual(procs, protocolo) == "loja_homolog"

    # homologação com pendência: volta para o RH corrigir e programar de novo (laço)
    r = _decidir(c, "ana.ribeiro", protocolo, "reprovado", observacao="Falta o comprovante")
    assert r.status_code == 200
    assert _etapa_atual(procs, protocolo) == "corrigir_pendencias"
    corrigido = {"comprovante_trct": ANEXO}
    assert _decidir(c, "gabriela.rocha", protocolo, "concluido", corrigido).status_code == 200
    assert _etapa_atual(procs, protocolo) == "programar_rescisao"
    # o que já foi preenchido volta na tela
    t = c.get(f"/api/pedidos/{protocolo}").json()["minha_tarefa"]
    assert t["valores"]["trct"] == ANEXO
    assert _decidir(c, "gabriela.rocha", protocolo, "aprovado").status_code == 200
    assert _decidir(c, "ana.ribeiro", protocolo, "aprovado").status_code == 200

    inst = procs.instancia(protocolo)
    assert inst is not None and inst.status == "concluida"
    titulos = [e.titulo for e in inst.eventos]
    assert (
        "Avisar a supervisão" in titulos and "Avisar diretoria, gerência regional e RH" in titulos
    )


def test_pediu_demissao_vai_direto_para_a_rescisao(
    c: TestClient, procs: RepositorioProcessosMemoria
) -> None:
    pd = {
        **COLABORADOR_DEMITIDO,
        "forma_desligamento": "PD",
        "carta_demissao_assinada": ANEXO,
    }
    protocolo = _enviar(c, pd)
    assert _etapa_atual(procs, protocolo) == "programar_rescisao"


def test_prazo_vencido_escala_para_o_rh_e_depois_segue_sozinho(
    c: TestClient, procs: RepositorioProcessosMemoria
) -> None:
    protocolo = _enviar(c, COLABORADOR_DEMITIDO)
    entrar(c, "admin")
    r = c.post(f"/api/admin/protocolos/{protocolo}/vencer-prazo")
    assert r.status_code == 200, r.text
    assert _etapa_atual(procs, protocolo) == "rh_aprovar"
    inst = procs.instancia(protocolo)
    assert inst is not None
    assert inst.tarefas[0].status == "vencida"
    # quem estava com a tarefa não a tem mais
    entrar(c, "bruno.costa")
    assert c.get(f"/api/pedidos/{protocolo}").json()["minha_tarefa"] is None

    # o RH também não decidiu: segue pelo cargo, sem aprovação
    entrar(c, "admin")
    assert c.post(f"/api/admin/protocolos/{protocolo}/vencer-prazo").status_code == 200
    assert _etapa_atual(procs, protocolo) == "supervisao_autorizar"
    # a supervisora também não: segue sem ela ("bypass")
    assert c.post(f"/api/admin/protocolos/{protocolo}/vencer-prazo").status_code == 200
    assert _etapa_atual(procs, protocolo) == "anexar_aviso"
    # etapa sem "se o prazo vencer": nada acontece
    assert c.post(f"/api/admin/protocolos/{protocolo}/vencer-prazo").status_code == 409


def test_vaga_externa_tenta_abrir_o_rh03_e_segue(
    c: TestClient, procs: RepositorioProcessosMemoria
) -> None:
    vaga = {**COLABORADOR_DEMITIDO, "forma_desligamento": "PD",
            "carta_demissao_assinada": ANEXO, "solicita_substituicao": "S",
            "tipo_vaga": "Externa"}  # fmt: skip
    protocolo = _enviar(c, vaga)
    rescisao = {"trct": ANEXO, "extrato_fgts": ANEXO}
    assert _decidir(c, "gabriela.rocha", protocolo, "aprovado", rescisao).status_code == 200
    inst = procs.instancia(protocolo)
    assert inst is not None
    # o RH.03 ainda não existe: fica no histórico e o pedido segue
    evento = next(e for e in inst.eventos if e.tipo == "subprocesso")
    assert "não aberto" in evento.titulo and "RH.03" in (evento.detalhe or "")
    assert _etapa_atual(procs, protocolo) == "loja_homolog"


def test_rh_rescisao_cancela_qualquer_pedido(c: TestClient) -> None:
    protocolo = _enviar(c, COLABORADOR_DEMITIDO)
    entrar(c, "gabriela.rocha")
    pedido = c.get(f"/api/pedidos/{protocolo}").json()
    assert pedido["pode_cancelar"] is True
    r = c.post(f"/api/pedidos/{protocolo}/cancelar", json={"motivo": "Funcionário desistiu"})
    assert r.status_code == 200 and r.json()["status"] == "cancelada"
    # outra função não cancela
    protocolo = _enviar_como(c, "ana.ribeiro", COLABORADOR_DEMITIDO)
    entrar(c, "bruno.costa")
    r = c.post(f"/api/pedidos/{protocolo}/cancelar", json={"motivo": "x"})
    assert r.status_code == 403


def _enviar_como(c: TestClient, login: str, respostas: dict[str, Any]) -> str:
    entrar(c, login)
    return _enviar(c, respostas)


def test_fluxo_pinta_so_a_saida_tomada_na_decisao(c: TestClient) -> None:
    protocolo = _enviar(c, COLABORADOR_DEMITIDO, "inicio_loja")
    entrar(c, "admin")
    s = c.get(f"/api/admin/protocolos/{protocolo}").json()
    caminho = [tuple(x) for x in s["caminho"]]
    assert caminho[0][0] == "inicio_loja"
    regras = {
        e.id
        for p in processos_exemplo()
        if p.codigo == "RH.01"
        for e in p.etapas
        if e.tipo == "regra"
    }
    passou = [de for de, _ in caminho if de in regras]
    assert passou  # o pedido passou por decisões
    for r in set(passou):  # cada passagem por uma decisão segue por uma única seta
        assert sum(1 for de, _ in caminho if de == r) == sum(1 for _, para in caminho if para == r)
    assert s["estados"]["inicio_supervisao"] == "pendente"


def test_processos_que_se_abrem_um_ao_outro_nao_entram_em_laco() -> None:
    from datetime import datetime

    from app.api.processos import criar_motor
    from app.catalogo.simulado import CatalogoSimulado
    from app.construtor.definicao import Processo

    def abre(codigo: str, outro: str) -> Processo:
        return Processo.model_validate(
            {
                "codigo": codigo,
                "nome": codigo,
                "area": "TI",
                "formulario": {"passos": []},
                "etapas": [
                    {"id": "inicio", "tipo": "inicio", "titulo": "Início"},
                    {"id": "abrir", "tipo": "subprocesso", "titulo": "Abrir",
                     "processoDestino": outro},
                    {"id": "fim", "tipo": "fim", "titulo": "Fim"},
                ],
            }
        )  # fmt: skip

    a, b = abre("AA.01", "BB.01"), abre("BB.01", "AA.01")
    procs = RepositorioProcessosMemoria([a, b])
    inst = procs.nova_instancia(a, "ana", {}, datetime.now())
    criar_motor(procs, CatalogoSimulado()).iniciar(a, inst)  # A abre B; B não reabre A
    assert inst.status == "concluida"
    pedidos = procs.todas_instancias()
    assert sorted(i.processo for i in pedidos) == ["AA.01", "BB.01"]
    filho = next(i for i in pedidos if i.processo == "BB.01")
    evento = next(e for e in filho.eventos if e.tipo == "subprocesso" and e.etapa_id == "abrir")
    assert "não aberto" in evento.titulo


def test_funcao_que_cancela_abre_os_anexos_do_pedido() -> None:
    from datetime import datetime

    from app.api.deps import UsuarioLogado
    from app.api.pedidos import pode_abrir_anexo

    rh01 = next(p for p in processos_exemplo() if p.codigo == "RH.01")
    procs = RepositorioProcessosMemoria([rh01])
    inst = procs.nova_instancia(rh01, "ana.ribeiro", {"espelho_ponto": ANEXO}, datetime.now())

    def quem(login: str) -> UsuarioLogado:
        return UsuarioLogado(id=1, login=login, nome=login, email=None, grupos=[], eh_dev=False)

    # a Gabriela (RH Rescisão, que cancela pedidos do RH.01) não tem tarefa nele, mas vê
    assert inst.tarefas == []
    assert pode_abrir_anexo("a1", "ana.ribeiro", quem("gabriela.rocha"), procs)
    assert not pode_abrir_anexo("a1", "ana.ribeiro", quem("bruno.costa"), procs)
