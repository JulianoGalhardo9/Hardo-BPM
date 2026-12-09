"""Validação das respostas de um formulário (vale igual no navegador e na API)."""

from collections.abc import Mapping
from datetime import date, timedelta
from typing import Any

from app.formularios.condicoes import avaliar
from app.formularios.esquema import Campo, Formulario, TipoCampo
from app.formularios.mascara import confere


def _vazio(v: Any) -> bool:
    return v is None or v == "" or v == []


def campos_visiveis(form: Formulario, respostas: Mapping[str, Any]) -> list[Campo]:
    return [c for c in form.campos() if avaliar(c.mostrar_quando, respostas)]


def _erro_de_tipo(campo: Campo, valor: Any) -> str | None:
    match campo.tipo:
        case TipoCampo.NUMERO:
            if campo.mascara:
                # número com formato (CPF, celular…): gravado como aparece, com a pontuação
                if not confere(str(valor), campo.mascara):
                    return f"Preencha no formato {campo.mascara}."
            elif isinstance(valor, bool) or not isinstance(valor, int | float):
                try:
                    float(str(valor).replace(",", "."))
                except ValueError:
                    return "Informe um número."
        case TipoCampo.DATA:
            try:
                d = date.fromisoformat(str(valor))
            except ValueError:
                return "Informe uma data válida."
            hoje = date.today()
            if campo.data_min is not None and d < hoje + timedelta(days=campo.data_min):
                minimo = hoje + timedelta(days=campo.data_min)
                return f"A data não pode ser antes de {minimo.strftime('%d/%m/%Y')}."
            if campo.data_max is not None and d > hoje + timedelta(days=campo.data_max):
                maximo = hoje + timedelta(days=campo.data_max)
                return f"A data não pode ser depois de {maximo.strftime('%d/%m/%Y')}."
        case TipoCampo.ESCOLHA_UNICA:
            if campo.opcoes and valor not in {o.valor for o in campo.opcoes}:
                return "Escolha uma das opções."
        case TipoCampo.ESCOLHA_MULTIPLA:
            validos = {o.valor for o in campo.opcoes}
            if not isinstance(valor, list) or (validos and not set(valor) <= validos):
                return "Escolha entre as opções."
        case TipoCampo.ANEXO:
            if not isinstance(valor, list) or not all(
                isinstance(a, dict) and isinstance(a.get("nome"), str) for a in valor
            ):
                return "Anexo inválido."
            if len(valor) > 20:
                return "No máximo 20 arquivos."
        case TipoCampo.TABELA:
            if not isinstance(valor, list) or not all(isinstance(lin, dict) for lin in valor):
                return "Tabela inválida."
            if len(valor) > 200:
                return "No máximo 200 linhas."
            for n, linha in enumerate(valor, start=1):
                for col in campo.colunas:
                    v = linha.get(col.id)
                    if _vazio(v):
                        if col.obrigatorio:
                            return f"Linha {n}: preencha “{col.rotulo}”."
                        continue
                    erro = _erro_de_tipo(col, v)
                    if erro:
                        return f"Linha {n}, “{col.rotulo}”: {erro}"
        case TipoCampo.LISTA:
            # objeto de banco de dados: a opção escolhida, ou o texto ou número lido
            if isinstance(valor, bool) or not isinstance(valor, str | int | float):
                return "Valor inválido."
            if len(str(valor)) > 4000:
                return "Texto longo demais."
        case TipoCampo.TEXTO | TipoCampo.TEXTO_LONGO:
            if not isinstance(valor, str | int):
                return "Valor inválido."
            if len(str(valor)) > 4000:
                return "Texto longo demais."
            if (
                campo.tipo == TipoCampo.TEXTO
                and campo.mascara
                and not confere(str(valor), campo.mascara)
            ):
                return f"Preencha no formato {campo.mascara}."
    return None


def validar_respostas(form: Formulario, respostas: Mapping[str, Any]) -> dict[str, str]:
    """Devolve {id_do_campo: mensagem}. Vazio = tudo certo.

    Campos escondidos pela condição e informativos não são cobrados.
    """
    erros: dict[str, str] = {}
    for campo in campos_visiveis(form, respostas):
        if campo.tipo in (TipoCampo.INFORMATIVO, TipoCampo.CONSULTA):
            continue
        valor = respostas.get(campo.id)
        if _vazio(valor):
            if campo.obrigatorio:
                erros[campo.id] = "Campo obrigatório."
            continue
        erro = _erro_de_tipo(campo, valor)
        if erro:
            erros[campo.id] = erro
    return erros


def limpar_respostas(form: Formulario, respostas: Mapping[str, Any]) -> dict[str, Any]:
    """Guarda só os campos conhecidos e visíveis (descarta lixo e campos escondidos)."""
    visiveis = {
        c.id
        for c in campos_visiveis(form, respostas)
        if c.tipo not in (TipoCampo.INFORMATIVO, TipoCampo.CONSULTA)
    }
    return {k: v for k, v in respostas.items() if k in visiveis and not _vazio(v)}
