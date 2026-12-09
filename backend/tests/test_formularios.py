import pytest
from pydantic import ValidationError

from app.formularios.condicoes import CondicaoInvalida, avaliar, campos_citados, validar
from app.formularios.esquema import Campo
from app.formularios.validacao import limpar_respostas, validar_respostas
from app.infra.exemplos import processos_exemplo


@pytest.mark.parametrize(
    ("cond", "respostas", "esperado"),
    [
        (None, {}, True),
        ({"campo": "wifi", "op": "=", "valor": "sim"}, {"wifi": "sim"}, True),
        ({"campo": "wifi", "op": "=", "valor": "sim"}, {"wifi": "nao"}, False),
        ({"campo": "qtd", "op": ">", "valor": 5}, {"qtd": 6}, True),
        ({"campo": "qtd", "op": ">", "valor": 5}, {"qtd": "7"}, True),
        ({"campo": "qtd", "op": ">", "valor": 5}, {}, False),
        ({"campo": "qtd", "op": "<=", "valor": 5}, {"qtd": "abc"}, False),
        ({"campo": "obs", "op": "contem", "valor": "URG"}, {"obs": "é urgente"}, True),
        ({"campo": "tags", "op": "contem", "valor": "a"}, {"tags": ["a", "b"]}, True),
        ({"campo": "x", "op": "vazio"}, {"x": ""}, True),
        ({"campo": "x", "op": "preenchido"}, {"x": "1"}, True),
        (
            {"e": [{"campo": "a", "op": "=", "valor": 1}, {"campo": "b", "op": "=", "valor": 2}]},
            {"a": 1, "b": 2},
            True,
        ),
        (
            {"ou": [{"campo": "a", "op": "=", "valor": 1}, {"campo": "b", "op": "=", "valor": 2}]},
            {"a": 0, "b": 2},
            True,
        ),
        ({"nao": {"campo": "a", "op": "=", "valor": 1}}, {"a": 1}, False),
    ],
)
def test_avaliar(cond: dict | None, respostas: dict, esperado: bool) -> None:  # type: ignore[type-arg]
    assert avaliar(cond, respostas) is esperado


def test_operador_desconhecido_e_recusado() -> None:
    with pytest.raises(CondicaoInvalida):
        avaliar({"campo": "a", "op": "__import__", "valor": "os"}, {})
    with pytest.raises(CondicaoInvalida):
        validar({"e": [{"campo": "a", "op": "eval"}]})


def test_campos_citados() -> None:
    cond = {"e": [{"campo": "a", "op": "=", "valor": 1}, {"nao": {"campo": "b", "op": "vazio"}}]}
    assert campos_citados(cond) == {"a", "b"}


# ---------- TI.01 ----------

FORM = processos_exemplo()[0].formulario

COMPLETO = {
    "requisicao_nome": "ana.ribeiro",
    "tipo_funcionario": "loja",
    "filial": "101",
    "funcionario": "200101",
    "erp": "sim",
    "pdv": "sim",
    "usuario_pdv": "MARINA.T",
    "wifi": "sim",
    "mac_address": "AA:BB:CC:DD:EE:FF",
}


def test_ti01_todas_as_condicoes_sao_validas() -> None:
    for campo in FORM.campos():
        validar(campo.mostrar_quando)


def test_ti01_completo_passa() -> None:
    assert validar_respostas(FORM, COMPLETO) == {}


def test_ti01_obrigatorios() -> None:
    erros = validar_respostas(FORM, {"tipo_funcionario": "loja", "wifi": "sim", "pdv": "sim"})
    assert {"filial", "funcionario", "usuario_pdv", "mac_address", "erp"} <= set(erros)


def test_ti01_campo_escondido_nao_e_cobrado_nem_guardado() -> None:
    respostas = {**COMPLETO, "wifi": "nao", "pdv": "nao"}
    del respostas["mac_address"]
    del respostas["usuario_pdv"]
    assert validar_respostas(FORM, respostas) == {}
    sujo = {**respostas, "mac_address": "11:22:33:44:55:66", "campo_inventado": "x"}
    assert "mac_address" not in limpar_respostas(FORM, sujo)
    assert "campo_inventado" not in limpar_respostas(FORM, sujo)


def test_ti01_opcao_invalida() -> None:
    assert "erp" in validar_respostas(FORM, {**COMPLETO, "erp": "talvez"})


@pytest.mark.parametrize("largura", [1, 2, 3, 4])
def test_larguras_aceitas(largura: int) -> None:
    # 1 = 1/3, 2 = 2/3, 3 = inteira e 4 = 1/2
    assert Campo(id="nome", tipo="texto", rotulo="Nome", largura=largura).largura == largura


@pytest.mark.parametrize("largura", [0, 5])
def test_largura_fora_das_opcoes_e_recusada(largura: int) -> None:
    with pytest.raises(ValidationError):
        Campo(id="nome", tipo="texto", rotulo="Nome", largura=largura)


def test_valor_por_condicao_usa_a_primeira_regra_que_bate() -> None:
    from app.formularios.condicoes import valor_por_condicao

    regras = [
        ({"campo": "cor", "op": "=", "valor": "verde"}, "120"),
        ({"campo": "cor", "op": "=", "valor": "azul"}, "100"),
    ]
    assert valor_por_condicao(regras, {"cor": "verde"}) == (True, "120")
    assert valor_por_condicao(regras, {"cor": "azul"}) == (True, "100")
    assert valor_por_condicao(regras, {"cor": "rosa"}) == (False, None)


def test_campo_aceita_valores_por_condicao() -> None:
    c = Campo.model_validate(
        {
            "id": "preco",
            "tipo": "escolha_unica",
            "rotulo": "Preço",
            "opcoes": [{"valor": "100", "rotulo": "100 reais"}],
            "valoresPorCondicao": [
                {"se": {"campo": "cor", "op": "=", "valor": "azul"}, "valor": "100"}
            ],
        }
    )
    assert c.valores_por_condicao[0].valor == "100"


def test_igual_em_escolha_multipla_e_ter_a_opcao_marcada() -> None:
    cond = {"campo": "cor", "op": "=", "valor": "azul"}
    assert avaliar(cond, {"cor": ["azul", "rosa"]})
    assert not avaliar(cond, {"cor": ["rosa"]})
    assert avaliar({"campo": "cor", "op": "!=", "valor": "azul"}, {"cor": ["rosa"]})


def test_formato_do_texto() -> None:
    from app.formularios.esquema import Campo, Formulario, Passo, Secao, TipoCampo
    from app.formularios.mascara import confere, padrao_valido
    from app.formularios.validacao import validar_respostas

    assert confere("123.456.789-01", "000.000.000-00")
    assert not confere("12345678901", "000.000.000-00")
    assert confere("(11) 98765-4321", "(00) 00000-0000")
    assert confere("ABC1D23", "AAA0*00")
    assert not padrao_valido("---") and padrao_valido("000-000")

    cpf = Campo(id="cpf", tipo=TipoCampo.TEXTO, rotulo="CPF", mascara="000.000.000-00")
    form = Formulario(passos=[Passo(titulo="A", secoes=[Secao(campos=[cpf])])])
    assert validar_respostas(form, {"cpf": "123.456.789-01"}) == {}
    assert validar_respostas(form, {"cpf": "123.456"}) == {
        "cpf": "Preencha no formato 000.000.000-00."
    }
    assert validar_respostas(form, {}) == {}  # vazio e não obrigatório: tudo bem


def test_formato_do_numero() -> None:
    from app.formularios.esquema import Campo, Formulario, Passo, Secao, TipoCampo
    from app.formularios.validacao import validar_respostas

    cel = Campo(id="cel", tipo=TipoCampo.NUMERO, rotulo="Celular", mascara="(00)00000-0000")
    form = Formulario(passos=[Passo(titulo="A", secoes=[Secao(campos=[cel])])])
    assert validar_respostas(form, {"cel": "(11)98765-4321"}) == {}
    assert validar_respostas(form, {"cel": "11987654321"}) == {
        "cel": "Preencha no formato (00)00000-0000."
    }
    # sem formato, o número continua livre
    livre = Campo(id="n", tipo=TipoCampo.NUMERO, rotulo="Qtd")
    form2 = Formulario(passos=[Passo(titulo="A", secoes=[Secao(campos=[livre])])])
    assert validar_respostas(form2, {"n": "12,5"}) == {}
