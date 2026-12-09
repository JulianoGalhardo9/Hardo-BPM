"""Número das versões como a pessoa vê: sobe de 1 em 1 quando o fluxo muda, e de 0.1 em 0.1
quando só muda o resto (formulário, nomes, exportação). Ex.: 5 → 5.1 → 5.2 → 6.

Por dentro a versão continua um inteiro sequencial (1, 2, 3…), que é o que os pedidos guardam;
o rótulo é só a forma de mostrar.
"""

from typing import Any

from app.construtor.definicao import Processo


def _fluxo(p: Processo) -> tuple[list[dict[str, Any]], list[tuple[str, str]]]:
    """O que o motor executa: etapas (sem a posição no desenho) e setas."""
    etapas = [e.model_dump(exclude={"posicao"}) for e in p.etapas]
    ids = [e.id for e in p.etapas]
    # sem setas gravadas o fluxo segue a ordem da lista: é o mesmo que as setas em sequência
    setas = [tuple(t) for t in p.transicoes] or list(zip(ids, ids[1:], strict=False))
    return etapas, setas  # type: ignore[return-value]


def mesmo_fluxo(a: Processo, b: Processo) -> bool:
    return _fluxo(a) == _fluxo(b)


def _partes(rotulo: str) -> tuple[int, int]:
    maior, _, menor = rotulo.partition(".")
    return int(maior), int(menor or 0)


def proximo(anterior: Processo | None, rotulo_anterior: str | None, novo: Processo) -> str:
    """Rótulo da versão `novo`, publicada depois de `anterior` (que tinha `rotulo_anterior`)."""
    if anterior is None or rotulo_anterior is None:
        return "1"
    maior, menor = _partes(rotulo_anterior)
    if mesmo_fluxo(anterior, novo):
        return f"{maior}.{menor + 1}"
    return str(maior + 1)


def em_sequencia(versoes: list[Processo]) -> dict[int, str]:
    """Rótulos de uma lista de versões publicadas, na ordem (para as que não têm guardado)."""
    saida: dict[int, str] = {}
    anterior: Processo | None = None
    for p in versoes:
        saida[p.versao] = proximo(anterior, saida.get(anterior.versao) if anterior else None, p)
        anterior = p
    return saida
