"""Componente "Objeto de banco de dados": procedure, view, tabela ou função (simulados)."""

from typing import Any

from app.api.construtor import _info_catalogo
from app.api.processos import _conferir_listas, consultar, opcoes
from app.catalogo.simulado import CatalogoSimulado
from app.construtor.validacao import _verificar_lista
from app.formularios.esquema import Campo, Formulario

CAT = CatalogoSimulado()


def _campo(tipo: str = "lista", **lista: Any) -> Campo:
    return Campo.model_validate({"id": "obj", "tipo": tipo, "rotulo": "Objeto", "lista": lista})


def _erros(c: Campo, existentes: set[str] | None = None) -> list[str]:
    msgs: list[str] = []
    _verificar_lista(
        c,
        existentes or {"obj", "registro", "valor"},
        _info_catalogo(CAT),
        lambda _i, m: msgs.append(m),
    )
    return msgs


def test_view_lista_os_valores_da_coluna_sem_repetir() -> None:
    c = _campo(objeto="view", procedure="VW_LOJAS_ATIVAS", coluna="marca")
    assert [o.valor for o in opcoes(CAT, c, {})] == ["Alfa", "Beta", "Gama"]


def test_tabela_como_lista() -> None:
    c = _campo(objeto="tabela", procedure="TB_TIPOS_DESPESA", coluna="tipo")
    assert opcoes(CAT, c, {})[0].rotulo == "Transporte"


def test_procedure_sem_coluna_continua_com_id_e_rotulo() -> None:
    c = _campo(procedure="FIN01_LISTA_COLABORADORES", parametros={"@filial": "filial"})
    o = opcoes(CAT, c, {"filial": "101"})[0]
    assert (o.valor, o.rotulo) == ("C101", "C101 - PAULO HENRIQUE DIAS")


def test_funcao_como_texto_le_a_coluna_com_o_parametro() -> None:
    c = _campo(
        objeto="funcao",
        procedure="FN_DADOS_CENTRO_CUSTO",
        coluna="centro",
        exibicao="texto",
        parametros={"@centro_custo": "registro"},
        preenche={"orcamento": "valor"},
    )
    assert consultar(CAT, c, {}).encontrado is False  # falta o registro
    assert consultar(CAT, c, {"registro": "0025847"}).valores["centro"] == "OPERAÇÃO DA LOJA"

    def enviar(campo: Campo, valor: Any) -> dict[str, Any]:
        form = Formulario.model_validate(
            {"passos": [{"titulo": "A", "secoes": [{"campos": [campo.model_dump(by_alias=True)]}]}]}
        )
        respostas: dict[str, Any] = {"registro": "0025847", "obj": valor, "valor": "x"}
        assert _conferir_listas(form, respostas, CAT) == {}
        return respostas

    # somente leitura: o servidor lê de novo e o que veio do navegador não vale
    r = enviar(c.model_copy(update={"somente_leitura": True}), "inventado")
    assert (r["obj"], r["valor"]) == ("OPERAÇÃO DA LOJA", "R$ 877,60")
    # sem somente leitura: a pessoa pode mudar o valor sugerido (vazio, vale o do banco)
    assert enviar(c, "mudei")["obj"] == "mudei"
    assert enviar(c, "")["obj"] == "OPERAÇÃO DA LOJA"


def test_verificacao_do_objeto_de_banco() -> None:
    assert _erros(_campo(objeto="view", procedure="VW_CARGOS", coluna="cargo")) == []
    assert "Escolha a coluna" in _erros(_campo(objeto="view", procedure="VW_CARGOS"))[0]
    assert "não é uma tabela" in _erros(_campo(objeto="tabela", procedure="VW_CARGOS"))[0]
    assert "não existe" in _erros(_campo(objeto="view", procedure="VW_CARGOS", coluna="x"))[0]
    # a procedure que grava fica na Automação do fluxo
    acao = _campo("consulta", procedure="FIN01_REGISTRA_REEMBOLSO")
    assert "Automação do fluxo" in _erros(acao)[0]
    # o botão precisa de procedure ou função
    botao = _campo("consulta", objeto="view", procedure="VW_CARGOS", coluna="cargo")
    assert "precisa de uma procedure ou função" in _erros(botao)[0]
    # parâmetro sem campo ligado
    fn = _campo(
        objeto="funcao", procedure="FN_DADOS_CENTRO_CUSTO", coluna="centro", exibicao="texto"
    )
    assert "@centro_custo" in _erros(fn)[0]
    # função como texto sem o OUT "Este componente"
    sem = _campo(
        objeto="funcao",
        procedure="FN_DADOS_CENTRO_CUSTO",
        exibicao="texto",
        parametros={"@centro_custo": "registro"},
    )
    assert "Este componente" in _erros(sem)[0]
    # a saída não pode ir para o componente que é a entrada
    duplo = _campo(
        objeto="funcao",
        procedure="FN_DADOS_CENTRO_CUSTO",
        coluna="centro",
        exibicao="texto",
        parametros={"@centro_custo": "registro"},
        preenche={"orcamento": "registro"},
    )
    assert "entrada (IN)" in _erros(duplo)[0]


def test_entrada_e_saida_editadas_a_mao() -> None:
    base: dict[str, Any] = {
        "objeto": "funcao",
        "procedure": "FN_DADOS_CENTRO_CUSTO",
        "coluna": "centro",
        "exibicao": "texto",
    }
    # saída ainda sem componente: não é erro e não preenche nada
    ok = _campo(**base, parametros={"@centro_custo": "registro"}, preenche={"orcamento": ""})
    assert _erros(ok) == []
    assert ok.lista is not None and ok.lista.saidas == {}
    # parâmetro adicionado que a função não recebe
    extra = _campo(**base, parametros={"@centro_custo": "registro", "@loja": "valor"})
    assert any("não recebe o parâmetro @loja" in m for m in _erros(extra))
    # parâmetro adicionado ainda sem componente
    vazio = _campo(**base, parametros={"@centro_custo": ""})
    assert "não está ligado" in _erros(vazio)[0]


def test_botao_obrigatorio_precisa_ser_apertado() -> None:
    botao = Campo.model_validate(
        {
            "id": "validar",
            "tipo": "consulta",
            "rotulo": "Validar CPF",
            "obrigatorio": True,
            "lista": {"procedure": "TI01_VALIDA_CPF", "parametros": {"@cpf": "cpf"}},
        }
    )
    form = Formulario.model_validate(
        {"passos": [{"titulo": "A", "secoes": [{"campos": [botao.model_dump(by_alias=True)]}]}]}
    )
    assert _conferir_listas(form, {"cpf": "1"}, CAT) == {"validar": "Aperte o botão “Validar CPF”."}
    assert _conferir_listas(form, {"cpf": "1", "validar": True}, CAT) == {}


def test_filtro_de_retorno_da_view() -> None:
    filtro = {"coluna": "filial", "op": "=", "campo": "filial"}
    c = _campo(objeto="view", procedure="VW_FUNCIONARIOS", coluna="nome", filtros=[filtro])
    assert opcoes(CAT, c, {}) == []  # espera a filial ser escolhida
    nomes = [o.valor for o in opcoes(CAT, c, {"filial": "102"})]
    assert nomes == ["RENATA BORGES LIMA", "TIAGO NUNES FARIA"]
    # valor fixo e "contém"
    fixo = {"coluna": "cargo", "op": "contem", "valor": "gerente"}
    g = _campo(objeto="view", procedure="VW_FUNCIONARIOS", coluna="nome", filtros=[fixo])
    # SUBGERENTE também contém "gerente"
    gerentes = ["MARINA ALVES TEIXEIRA", "RENATA BORGES LIMA", "CAMILA DUARTE SILVA"]
    assert [o.valor for o in opcoes(CAT, g, {})] == gerentes
    # sem filtro, traz todos
    todos = _campo(objeto="view", procedure="VW_FUNCIONARIOS", coluna="nome")
    assert len(opcoes(CAT, todos, {})) > len(nomes)


def test_verificacao_do_filtro() -> None:
    def com(f: dict[str, Any]) -> list[str]:
        return _erros(
            _campo(objeto="view", procedure="VW_FUNCIONARIOS", coluna="nome", filtros=[f]),
            {"obj", "filial"},
        )

    assert com({"coluna": "filial", "campo": "filial"}) == []
    assert "não tem" in com({"coluna": "loja", "campo": "filial"})[0]
    assert "apagado" in com({"coluna": "filial", "campo": "sumiu"})[0]
    assert "não diz o valor" in com({"coluna": "filial"})[0]


def test_obrigatorio_somente_leitura_sem_valor_nao_publica() -> None:
    """Lista marcada como somente leitura, sem nada que a preencha: ninguém enviaria o pedido."""
    from app.construtor.validacao import verificar
    from app.infra.exemplos import processos_exemplo

    p = processos_exemplo()[1].model_copy(deep=True)  # FIN.01
    filial = next(c for c in p.formulario.campos() if c.id == "filial")
    filial.somente_leitura = True
    msgs = [x.mensagem for x in verificar(p, _info_catalogo(CatalogoSimulado()))]
    assert any("nada o preenche" in m for m in msgs), msgs

    filial.padrao = "101"  # com valor padrão já serve
    assert not any(
        "nada o preenche" in x.mensagem for x in verificar(p, _info_catalogo(CatalogoSimulado()))
    )
