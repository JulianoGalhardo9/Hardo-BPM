"""Formato (máscara) do campo de texto: `0` = número, `A` = letra, `*` = letra ou número.

Os outros caracteres aparecem como estão. Ex.: CPF "000.000.000-00", celular "(00) 00000-0000".
O valor é gravado como aparece na tela (com a pontuação).
"""

import re

CORINGAS = {"0": r"\d", "A": r"[A-Za-zÀ-ÿ]", "*": r"[A-Za-zÀ-ÿ0-9]"}
LIMITE = 60


def padrao_valido(mascara: str) -> bool:
    return 0 < len(mascara) <= LIMITE and any(c in CORINGAS for c in mascara)


def confere(valor: str, mascara: str) -> bool:
    regex = "".join(CORINGAS.get(c, re.escape(c)) for c in mascara)
    return re.fullmatch(regex, valor) is not None
