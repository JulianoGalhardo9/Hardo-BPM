"""Motor puro: sem banco, sem API."""

from collections.abc import Mapping
from datetime import date, datetime
from typing import Any

import pytest

from app.construtor.definicao import Processo
from app.motor.motor import (
    DecisaoInvalida,
    Instancia,
    Motor,
    Status,
    TarefaJaConcluida,
    somar_dias_uteis,
)

AGORA = datetime(2026, 12, 4, 10, 0)  # sexta-feira


class ExecutorFalso:
    def __init__(self, falhar: bool = False) -> None:
        self.chamadas: list[tuple[str, dict[str, Any]]] = []
        self.falhar = falhar

    def executar(self, nome: str, parametros: Mapping[str, Any]) -> list[dict[str, Any]]:
        self.chamadas.append((nome, dict(parametros)))
        if nome.endswith("_RESP"):
            return [{"login": "gerente"}]
        if self.falhar:
            raise RuntimeError("timeout")
        return [{"resultado": "ok"}]


def _processo(etapas: list[dict[str, Any]]) -> Processo:
    return Processo.model_validate(
        {
            "codigo": "TT.01",
            "nome": "Teste",
            "area": "TI",
            "descricao": "",
            "formulario": {"passos": []},
            "etapas": [{"id": "inicio", "tipo": "inicio", "titulo": "Enviado"}, *etapas],
        }
    )


APROVACAO = {
    "id": "aprov",
    "tipo": "aprovacao",
    "titulo": "Aprovação",
    "responsavel": {"descricao": "Gerência", "procedure": "X_RESP", "parametros": {"@f": "filial"}},
    "prazoDiasUteis": 2,
}
AUTOMACAO = {
    "id": "auto",
    "tipo": "automacao",
    "titulo": "Executar",
    "procedure": "X_ACAO",
    "parametros": {"@protocolo": "$protocolo", "@qtd": "quantidade"},
}
FIM = {"id": "fim", "tipo": "fim", "titulo": "Concluído"}


def _motor(executor: ExecutorFalso) -> Motor:
    ids = iter(range(1, 100))
    return Motor(executor=executor, relogio=lambda: AGORA, novo_id_tarefa=lambda: next(ids))


def _inst(dados: dict[str, Any] | None = None) -> Instancia:
    return Instancia("500", "TT.01", 1, "ana", dados or {"filial": "101", "quantidade": 3}, AGORA)


def test_dias_uteis_pula_fim_de_semana_e_feriado() -> None:
    assert somar_dias_uteis(date(2026, 12, 4), 1) == date(2026, 12, 7)  # sex -> seg
    assert somar_dias_uteis(date(2026, 12, 4), 2, frozenset({date(2026, 12, 7)})) == date(
        2026, 12, 9
    )


def test_sem_aprovacao_vai_direto_ao_fim() -> None:
    ex = ExecutorFalso()
    inst = _inst()
    _motor(ex).iniciar(_processo([AUTOMACAO, FIM]), inst)
    assert inst.status == Status.CONCLUIDA
    nome, params = ex.chamadas[0]
    assert nome == "X_ACAO"
    assert params == {"@protocolo": "500", "@qtd": 3, "@chave_execucao": "500:auto:1"}
    assert [e.tipo for e in inst.eventos] == ["enviado", "automacao", "concluido"]


def test_automacao_repetida_num_laco_ganha_chave_nova() -> None:
    ex = ExecutorFalso()
    inst = _inst()
    devolve = {**APROVACAO, "aoReprovar": "auto"}
    motor = _motor(ex)
    p = _processo([AUTOMACAO, devolve, FIM])
    motor.iniciar(p, inst)
    t = inst.tarefa_aberta()
    assert t is not None
    motor.decidir(p, inst, t.id, "reprovado", "Refazer", "gerente", t.versao)
    chaves = [c["@chave_execucao"] for n, c in ex.chamadas if n == "X_ACAO"]
    assert chaves == ["500:auto:1", "500:auto:1#2"]


def test_aprovacao_cria_tarefa_com_prazo_e_responsavel() -> None:
    inst = _inst()
    _motor(ExecutorFalso()).iniciar(_processo([APROVACAO, AUTOMACAO, FIM]), inst)
    t = inst.tarefa_aberta()
    assert t is not None
    assert t.responsaveis == ("gerente",)
    assert t.prazo == date(2026, 12, 8)  # sex + 2 dias úteis
    assert inst.etapa_atual == "aprov"
    assert inst.status == Status.EM_ANDAMENTO


def test_aprovar_segue_ate_o_fim() -> None:
    p = _processo([APROVACAO, AUTOMACAO, FIM])
    ex = ExecutorFalso()
    m = _motor(ex)
    inst = _inst()
    m.iniciar(p, inst)
    t = inst.tarefa_aberta()
    assert t
    m.decidir(p, inst, t.id, "aprovado", "ok", "gerente", t.versao)
    assert inst.status == Status.CONCLUIDA
    assert t.concluida_por == "gerente"
    assert any(n == "X_ACAO" for n, _ in ex.chamadas)


def test_reprovar_exige_motivo_e_encerra() -> None:
    p = _processo([APROVACAO, AUTOMACAO, FIM])
    ex = ExecutorFalso()
    m = _motor(ex)
    inst = _inst()
    m.iniciar(p, inst)
    t = inst.tarefa_aberta()
    assert t
    with pytest.raises(DecisaoInvalida, match="motivo"):
        m.decidir(p, inst, t.id, "reprovado", "  ", "gerente", t.versao)
    m.decidir(p, inst, t.id, "reprovado", "Sem evidência", "gerente", t.versao)
    assert inst.status == Status.REPROVADA
    assert not any(n == "X_ACAO" for n, _ in ex.chamadas)  # automação não rodou


def test_so_o_responsavel_decide_e_uma_vez_so() -> None:
    p = _processo([APROVACAO, FIM])
    m = _motor(ExecutorFalso())
    inst = _inst()
    m.iniciar(p, inst)
    t = inst.tarefa_aberta()
    assert t
    with pytest.raises(DecisaoInvalida, match="não está com você"):
        m.decidir(p, inst, t.id, "aprovado", None, "intruso", t.versao)
    versao = t.versao
    m.decidir(p, inst, t.id, "aprovado", None, "gerente", versao)
    with pytest.raises(TarefaJaConcluida):  # segunda aba / outra pessoa
        m.decidir(p, inst, t.id, "aprovado", None, "gerente", versao)


def test_regra_desvia_o_caminho() -> None:
    regra = {
        "id": "r",
        "tipo": "regra",
        "titulo": "Quantidade alta?",
        "se": {"campo": "quantidade", "op": ">", "valor": 5},
        "entao": "aprov",
        "senao": "auto",
    }
    p = _processo([regra, APROVACAO, AUTOMACAO, FIM])
    poucos = _inst({"filial": "1", "quantidade": 2})
    _motor(ExecutorFalso()).iniciar(p, poucos)
    assert poucos.status == Status.CONCLUIDA and not poucos.tarefas
    muitos = _inst({"filial": "1", "quantidade": 9})
    _motor(ExecutorFalso()).iniciar(p, muitos)
    assert muitos.tarefa_aberta() is not None


def test_erro_na_automacao_encerra_o_pedido_sozinho() -> None:
    inst = _inst()
    _motor(ExecutorFalso(falhar=True)).iniciar(_processo([AUTOMACAO, FIM]), inst)
    assert inst.status == Status.ERRO_AUTOMACAO
    assert inst.concluida_em is not None and inst.etapa_atual is None
    assert inst.eventos[-2].tipo == "erro"
    assert inst.eventos[-2].detalhe == "timeout"
    assert inst.eventos[-1].tipo == "encerrado"
    assert "timeout" not in (inst.eventos[-1].detalhe or "")


def test_funcao_com_subfuncao_vai_so_para_quem_tem_a_loja() -> None:
    ids = iter(range(1, 100))
    lojas_de = {"101": ("bia", "caio"), "102": ("davi",)}
    motor = Motor(
        executor=ExecutorFalso(),
        relogio=lambda: AGORA,
        novo_id_tarefa=lambda: next(ids),
        membros_da_funcao=lambda _f: ("ana", "bia", "davi"),
        gerentes_da_loja=lambda loja: lojas_de.get(loja, ()),
    )
    etapa = {
        "id": "aprov",
        "tipo": "aprovacao",
        "titulo": "Aprovação",
        "responsavel": {"descricao": "Gerência", "funcao": "g", "campoLoja": "filial"},
    }
    p = _processo([etapa, FIM])

    def responsaveis(dados: dict[str, Any]) -> tuple[str, ...]:
        inst = _inst(dados)
        motor.iniciar(p, inst)
        return inst.tarefas[0].responsaveis

    assert responsaveis({"filial": "101"}) == ("bia",)  # caio tem a loja, mas não a função
    assert responsaveis({"filial": "102"}) == ("davi",)
    # ninguém da função tem a loja, ou o pedido não diz a loja: a função inteira
    assert responsaveis({"filial": "900"}) == ("ana", "bia", "davi")
    assert responsaveis({"quantidade": 1}) == ("ana", "bia", "davi")
