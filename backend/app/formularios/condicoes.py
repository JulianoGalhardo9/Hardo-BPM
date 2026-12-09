"""Interpretador de condições: árvore JSON com operadores fixos (nunca eval/exec).

Formato:
    {"campo": "wifi", "op": "=", "valor": "sim"}
    {"e": [cond, cond, ...]}
    {"ou": [cond, cond, ...]}
    {"nao": cond}
"""

from collections.abc import Callable, Mapping, Sequence
from typing import Any

Respostas = Mapping[str, Any]


class CondicaoInvalida(ValueError):
    pass


def _vazio(v: Any) -> bool:
    return v is None or v == "" or v == [] or v == {}


def _numero(v: Any) -> float:
    if isinstance(v, bool):
        raise CondicaoInvalida("booleano não é número")
    return float(v)


def _comparar(fn: Callable[[float, float], bool]) -> Callable[[Any, Any], bool]:
    def op(a: Any, b: Any) -> bool:
        if _vazio(a):
            return False
        try:
            return fn(_numero(a), _numero(b))
        except (TypeError, ValueError):
            return False

    return op


def _contem(a: Any, b: Any) -> bool:
    if isinstance(a, list):
        return b in a
    return isinstance(a, str) and str(b).lower() in a.lower()


OPERADORES: dict[str, Callable[[Any, Any], bool]] = {
    # resposta de escolha múltipla é uma lista: "=" quer dizer "tem essa opção marcada"
    "=": lambda a, b: b in a if isinstance(a, list) else a == b,
    "!=": lambda a, b: b not in a if isinstance(a, list) else a != b,
    ">": _comparar(lambda a, b: a > b),
    ">=": _comparar(lambda a, b: a >= b),
    "<": _comparar(lambda a, b: a < b),
    "<=": _comparar(lambda a, b: a <= b),
    "contem": _contem,
    "vazio": lambda a, _b: _vazio(a),
    "preenchido": lambda a, _b: not _vazio(a),
}


def avaliar(condicao: Mapping[str, Any] | None, respostas: Respostas) -> bool:
    """Sem condição, é verdadeiro."""
    if condicao is None:
        return True
    if "e" in condicao:
        return all(avaliar(c, respostas) for c in condicao["e"])
    if "ou" in condicao:
        return any(avaliar(c, respostas) for c in condicao["ou"])
    if "nao" in condicao:
        return not avaliar(condicao["nao"], respostas)
    op = OPERADORES.get(condicao.get("op", ""))
    if op is None or "campo" not in condicao:
        raise CondicaoInvalida(f"Condição inválida: {dict(condicao)}")
    return op(respostas.get(condicao["campo"]), condicao.get("valor"))


def campos_citados(condicao: Mapping[str, Any] | None) -> set[str]:
    """Campos usados numa condição (para validar na publicação)."""
    if condicao is None:
        return set()
    for chave in ("e", "ou"):
        if chave in condicao:
            return set().union(*(campos_citados(c) for c in condicao[chave]))
    if "nao" in condicao:
        return campos_citados(condicao["nao"])
    return {condicao["campo"]} if "campo" in condicao else set()


def validar(condicao: Mapping[str, Any] | None) -> None:
    """Lança CondicaoInvalida se a árvore tiver operador ou formato desconhecido."""
    if condicao is None:
        return
    for chave in ("e", "ou"):
        if chave in condicao:
            for c in condicao[chave]:
                validar(c)
            return
    if "nao" in condicao:
        validar(condicao["nao"])
        return
    if condicao.get("op") not in OPERADORES or "campo" not in condicao:
        raise CondicaoInvalida(f"Condição inválida: {dict(condicao)}")


def valor_por_condicao(
    regras: Sequence[tuple[Mapping[str, Any], Any]], respostas: Respostas
) -> tuple[bool, Any]:
    """Valor da primeira regra cuja condição bate: (achou, valor)."""
    for se, valor in regras:
        if avaliar(se, respostas):
            return True, valor
    return False, None
