"""Exportar dados da transação: comandos parametrizados, verificação e chamada pelo motor."""

from datetime import datetime
from typing import Any

from app.construtor.definicao import Exportacao, Processo, TabelaExportacao
from app.exportacao.comandos import DadosPedido, ExportadorSimulado, montar, verificar
from app.infra.exemplos import processos_exemplo


def _fin01() -> Processo:
    return processos_exemplo()[1].model_copy(deep=True)


def _pedido(dados: dict[str, Any]) -> DadosPedido:
    return DadosPedido("FIN.01-0007", "FIN.01", datetime(2026, 12, 3, 10), "em_andamento", dados)


def test_exemplo_fin01_tem_exportacao_valida() -> None:
    assert verificar(_fin01()) == []


def test_insert_update_gera_update_e_insert_com_parametros() -> None:
    malicioso = "x'); DROP TABLE dbo.EXP_FIN01_FORMULARIO; --"
    cmds = montar(_fin01(), _pedido({"requisicao_nome": malicioso, "itens": [{"item": "1"}]}))
    tabelas = [c.tabela for c in cmds]
    assert tabelas == ["dbo.EXP_FIN01_PEDIDO", "dbo.EXP_FIN01_FORMULARIO", "dbo.EXP_FIN01_ITENS"]
    form = cmds[1]
    sql = form.sql()
    assert sql.startswith("UPDATE [dbo].[EXP_FIN01_FORMULARIO] SET [Solicitante] = ?")
    assert "WHERE [Protocolo] = ?" in sql and "IF @@ROWCOUNT = 0" in sql
    assert malicioso not in sql  # valor só vai como parâmetro
    assert malicioso in form.parametros()
    assert sql.count("?") == len(form.parametros())
    item = cmds[2]
    assert ("Linha", 1) in {(c.nome, c.valor) for c in item.colunas}


def test_multiplos_inserts_so_insere() -> None:
    p = _fin01()
    p.exportacao.estrategia = "multiplos_inserts"
    cmds = montar(p, _pedido({}))
    assert all(c.sql().startswith("INSERT INTO") for c in cmds)


def test_desligada_nao_gera_nada() -> None:
    p = _fin01()
    p.exportacao.habilitada = False
    assert montar(p, _pedido({})) == []


def test_verificacao_recusa_nomes_invalidos_e_falta_de_chave() -> None:
    p = _fin01()
    p.exportacao = Exportacao(
        habilitada=True,
        transacao=TabelaExportacao(tabela="dbo.T; DROP", colunas={"$status": "Status"}),
        formulario=TabelaExportacao(
            tabela="dbo.F",
            colunas={"$protocolo": "Id", "motivo": "Id", "nao_existe": "X", "filial": "a b"},
        ),
    )
    msgs = [m for _i, m in verificar(p)]
    assert any("não é um nome de tabela válido" in m for m in msgs)
    assert any("transação" in m and "Protocolo" in m for m in msgs)
    assert any("repetida" in m for m in msgs)
    assert any("“nao_existe” não existe" in m for m in msgs)
    assert any("“a b” não é um nome de coluna válido" in m for m in msgs)


def test_simulado_nao_grava_e_guarda_o_lote() -> None:
    exp = ExportadorSimulado()
    cmds = montar(_fin01(), _pedido({}))
    exp.exportar("FIN.01-0007", cmds)
    assert exp.lotes["FIN.01-0007"] == cmds
