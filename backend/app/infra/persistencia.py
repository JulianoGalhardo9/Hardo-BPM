"""Protótipo: guarda os dados da memória num arquivo local, para não perder tudo ao reiniciar a API.

Só vale em desenvolvimento e sem banco. O arquivo fica na máquina (pasta `dados/`, fora do git)
e é escrito pela própria API depois de cada alteração. No MVP isso sai: os dados vão para o
schema `bpm`.

Cada repositório em memória diz o que guardar no atributo `_PERSISTIR` (nomes dos seus atributos).
O formato é pickle porque os objetos são dataclasses e modelos Pydantic com datas; o arquivo só é
lido se foi escrito por esta mesma API.
"""

import logging
import os
import pickle
import threading
from collections.abc import Callable
from pathlib import Path
from typing import Any

log = logging.getLogger(__name__)

_VERSAO_FORMATO = 1


class ArquivoDados:
    def __init__(self, caminho: str | Path, objetos: dict[str, Callable[[], Any]]) -> None:
        """`objetos`: nome → função que devolve o repositório atual (os testes os trocam)."""
        self.caminho = Path(caminho)
        self._objetos = objetos
        self._trava = threading.Lock()

    def _repos(self) -> dict[str, Any]:
        return {nome: pegar() for nome, pegar in self._objetos.items()}

    def salvar(self) -> None:
        with self._trava:
            conteudo = self._retrato()
            self.caminho.parent.mkdir(parents=True, exist_ok=True)
            temporario = self.caminho.with_suffix(".tmp")
            temporario.write_bytes(conteudo)
            os.replace(temporario, self.caminho)  # troca de uma vez: nunca fica pela metade

    def _retrato(self, tentativas: int = 3) -> bytes:
        """A memória em bytes. Outra requisição pode mudar um dicionário enquanto ele é copiado
        ("changed size during iteration"): aí tenta de novo."""
        for tentativa in range(tentativas):
            try:
                estado = {
                    nome: {attr: getattr(repo, attr) for attr in repo._PERSISTIR}
                    for nome, repo in self._repos().items()
                }
                return pickle.dumps({"versao": _VERSAO_FORMATO, "estado": estado})
            except RuntimeError:
                if tentativa == tentativas - 1:
                    raise
        raise AssertionError("inalcançável")

    def carregar(self) -> bool:
        """Devolve True se havia um arquivo e ele foi lido; senão os exemplos continuam."""
        if not self.caminho.exists():
            return False
        try:
            with self.caminho.open("rb") as f:
                conteudo = pickle.load(f)  # noqa: S301 - arquivo escrito por esta API, local
            if conteudo.get("versao") != _VERSAO_FORMATO:
                raise ValueError("formato diferente")
            estado: dict[str, dict[str, Any]] = conteudo["estado"]
        except Exception:
            log.exception("Não deu para ler %s; seguindo com os dados de exemplo", self.caminho)
            return False
        for nome, repo in self._repos().items():
            for attr, valor in estado.get(nome, {}).items():
                if attr in repo._PERSISTIR:
                    setattr(repo, attr, valor)
        log.info("Dados do protótipo lidos de %s", self.caminho)
        return True
