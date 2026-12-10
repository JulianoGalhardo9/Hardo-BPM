"""Integração por HTTP: chama a API de outro sistema cadastrada em Fontes de dados.

Os parâmetros vão sem o @ (ex.: @filial → filial): no corpo JSON (POST, PUT) ou na URL (GET).
A resposta precisa ser JSON: uma lista de objetos (cada um vira uma linha), um objeto (uma linha)
ou, com `caminho_resposta` (ex.: "dados.itens"), a lista que está dentro dele.
"""

from collections.abc import Mapping
from typing import Any

import httpx

from app.catalogo.banco import ErroDaIntegracao
from app.catalogo.fontes import ObjetoCatalogo

Linha = dict[str, Any]


class ExecutorHttp:
    def __init__(self, tempo_limite: int, cliente: httpx.Client | None = None) -> None:
        self._tempo = tempo_limite
        self._cliente = cliente  # os testes passam um cliente com transporte falso

    def chamar(self, obj: ObjetoCatalogo, parametros: Mapping[str, Any]) -> list[Linha]:
        dados = {p.lstrip("@"): v for p, v in parametros.items() if p in obj.parametros}
        cabecalhos = dict(obj.cabecalhos)
        chave = parametros.get("@chave_execucao")
        if chave:  # o outro sistema pode usar para ignorar repetições
            cabecalhos["Idempotency-Key"] = str(chave)
        metodo = obj.metodo.upper()
        argumentos: dict[str, Any] = {"headers": cabecalhos}
        if metodo == "GET":
            argumentos["params"] = {k: "" if v is None else v for k, v in dados.items()}
        else:
            argumentos["json"] = dados
        cliente = self._cliente or httpx.Client(timeout=self._tempo, follow_redirects=False)
        try:
            resposta = cliente.request(metodo, obj.url, **argumentos)
        except httpx.HTTPError as erro:
            raise ErroDaIntegracao(f"{obj.nome}: não respondeu ({type(erro).__name__})") from erro
        finally:
            if self._cliente is None:
                cliente.close()
        if resposta.status_code >= 400:
            raise ErroDaIntegracao(
                f"{obj.nome}: HTTP {resposta.status_code} {resposta.text[:300]}".strip()
            )
        if not resposta.content:
            return []
        try:
            corpo = resposta.json()
        except ValueError as erro:
            raise ErroDaIntegracao(f"{obj.nome}: a resposta não é JSON") from erro
        return _linhas(_dentro(corpo, obj.caminho_resposta))


def _dentro(corpo: Any, caminho: str) -> Any:
    for parte in [p for p in caminho.split(".") if p.strip()]:
        if not isinstance(corpo, dict) or parte not in corpo:
            raise ErroDaIntegracao(f"a resposta não tem “{caminho}”")
        corpo = corpo[parte]
    return corpo


def _linhas(corpo: Any) -> list[Linha]:
    if isinstance(corpo, list):
        return [x if isinstance(x, dict) else {"valor": x} for x in corpo]
    if isinstance(corpo, dict):
        return [corpo]
    if corpo is None:
        return []
    return [{"valor": corpo}]
