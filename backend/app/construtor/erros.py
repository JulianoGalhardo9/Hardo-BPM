"""Traduz um erro de formato do rascunho numa mensagem clara, com o lugar onde ele está.

O Pydantic diz, por exemplo, `formulario.passos.0.secoes.1.campos.2.id: String should match
pattern`. Quem monta o processo precisa ler "Formulário › Aba 1 › Bloco 2: o componente
“CPF” tem uma informação inválida" e ser levado até ele.
"""

from collections.abc import Sequence
from dataclasses import dataclass
from typing import Any

from pydantic_core import ErrorDetails

# o que cada informação de um componente é, para quem monta o processo
_INFO_CAMPO = {
    "id": "o identificador",
    "rotulo": "a pergunta",
    "tipo": "o tipo",
    "largura": "a largura",
    "opcoes": "as opções",
    "lista": "a procedure",
    "mostrarQuando": "a condição para aparecer",
    "valoresPorCondicao": "o valor que depende de outra resposta",
    "colunas": "as colunas",
}


@dataclass(frozen=True)
class ErroDeFormato:
    mensagem: str
    onde: str | None  # "comecar", "formulario", "etapas", "exportacao"
    item: str | None  # id do campo, da etapa ou da raia


def _pegar(dados: Any, caminho: Sequence[int | str]) -> Any:
    for parte in caminho:
        try:
            dados = dados[parte]
        except (KeyError, IndexError, TypeError):
            return None
    return dados


def _texto(valor: Any) -> str | None:
    return valor.strip() if isinstance(valor, str) and valor.strip() else None


def explicar(erros: Sequence[ErrorDetails], corpo: dict[str, Any]) -> ErroDeFormato:
    """Explica o primeiro erro (corrigido ele, o próximo aparece)."""
    loc = tuple(erros[0]["loc"]) if erros else ()
    tipo = erros[0]["type"] if erros else ""
    falta = tipo == "missing"
    raiz = loc[0] if loc else None

    if raiz == "nome":
        return ErroDeFormato(
            "Escreva o nome do processo, com 3 a 120 letras."
            if not falta
            else "O processo ficou sem nome. Escreva o nome dele.",
            "comecar",
            None,
        )
    if raiz == "area":
        return ErroDeFormato(
            "Escreva a área do processo (ex.: RH, TI, Comercial).", "comecar", None
        )

    if raiz == "raias" and len(loc) > 1:
        raia = _pegar(corpo, loc[:2]) or {}
        nome = _texto(raia.get("nome")) if isinstance(raia, dict) else None
        item = raia.get("id") if isinstance(raia, dict) else None
        quem = f"A função “{nome}”" if nome else f"A função {int(loc[1]) + 1} do desenho"
        oque = "ficou sem nome" if loc[2:] == ("nome",) else "tem uma informação inválida"
        return ErroDeFormato(f"Fluxo: {quem} {oque}. Clique nela e confira.", "etapas", item)

    if raiz == "etapas" and len(loc) > 1:
        etapa = _pegar(corpo, loc[:2]) or {}
        titulo = _texto(etapa.get("titulo")) if isinstance(etapa, dict) else None
        item = etapa.get("id") if isinstance(etapa, dict) else None
        quem = f"a etapa “{titulo}”" if titulo else f"a etapa {int(loc[1]) + 1}"
        return ErroDeFormato(
            f"Fluxo: {quem} tem uma informação inválida. Clique nela e confira.", "etapas", item
        )

    if raiz == "formulario":
        partes = list(loc)
        lugar = ["Formulário"]
        if "passos" in partes:
            i = partes.index("passos")
            if i + 1 < len(partes):
                lugar.append(f"Aba {int(partes[i + 1]) + 1}")
        if "secoes" in partes:
            i = partes.index("secoes")
            if i + 1 < len(partes):
                lugar.append(f"Bloco {int(partes[i + 1]) + 1}")
        if "campos" in partes:
            i = partes.index("campos")
            campo = _pegar(corpo, partes[: i + 2]) or {}
            rotulo = _texto(campo.get("rotulo")) if isinstance(campo, dict) else None
            item = campo.get("id") if isinstance(campo, dict) else None
            info = _INFO_CAMPO.get(str(partes[i + 2]) if i + 2 < len(partes) else "", "")
            quem = f"o componente “{rotulo}”" if rotulo else "um componente"
            de_quem = f"do componente “{rotulo}”" if rotulo else "de um componente"
            return ErroDeFormato(
                f"{' › '.join(lugar)}: confira {info} {de_quem} (está vazio ou inválido)."
                if info
                else f"{' › '.join(lugar)}: {quem} tem uma informação inválida.",
                "formulario",
                item if isinstance(item, str) else None,
            )
        return ErroDeFormato(
            f"{' › '.join(lugar)}: há uma informação inválida.", "formulario", None
        )

    if raiz == "exportacao":
        return ErroDeFormato(
            "Exportar dados: há uma informação inválida. Confira as tabelas e colunas.",
            "exportacao",
            None,
        )

    return ErroDeFormato(
        "Não foi possível salvar o rascunho: há uma informação em formato inválido. "
        "Desfaça a última alteração e tente de novo.",
        None,
        None,
    )
