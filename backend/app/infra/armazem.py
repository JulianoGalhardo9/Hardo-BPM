"""Guarda a memória da API num banco de dados (SQLite, PostgreSQL ou SQL Server).

Os repositórios continuam trabalhando na memória; depois de cada alteração, o armazém grava no
banco só o que mudou, numa tabela única (`bpm_registro`): uma linha por item de cada coleção
(ex.: um pedido, um usuário, um processo), em JSON (`codec.py`). Ao subir, a API lê tudo de volta.

Cada repositório diz o que guardar no atributo `_PERSISTIR` (nomes dos seus atributos):
- dicionário: uma linha por chave;
- lista: uma linha por item, com um número de sequência que acompanha o item (as listas só
  crescem no fim; apagar um item não muda a chave dos outros);
- o resto (contadores, conjuntos): uma linha só.

Um item com o método `_impressao()` só é convertido de novo quando a impressão muda (ex.: um
pedido muda de histórico, de tarefa ou de situação): é o que mantém a gravação rápida com
muitos pedidos.

Limite: uma instância da API por banco (sem vários processos gravando o mesmo banco).
"""

import hashlib
import json
import logging
import threading
import time
from collections.abc import Callable, Iterator
from datetime import UTC, datetime
from pathlib import Path
from typing import Any

from sqlalchemy import (
    Column,
    DateTime,
    Engine,
    MetaData,
    String,
    Table,
    UnicodeText,
    create_engine,
    delete,
    insert,
    select,
    update,
)
from sqlalchemy.engine import make_url
from sqlalchemy.exc import OperationalError

from app.infra.codec import de_json, para_json

log = logging.getLogger(__name__)

_metadata = MetaData()
REGISTRO = Table(
    "bpm_registro",
    _metadata,
    Column("colecao", String(80), primary_key=True),  # ex.: processos._instancias
    Column("chave", String(300), primary_key=True),  # ex.: k:"510001" ou s:000000000012
    Column("dados", UnicodeText, nullable=False),
    Column("atualizado_em", DateTime, nullable=False),
)

Chave = tuple[str, str]


def criar_motor_banco(url: str) -> Engine:
    """Motor do SQLAlchemy para a URL do banco (SQLite cria a pasta do arquivo)."""
    u = make_url(url)
    argumentos: dict[str, Any] = {"pool_pre_ping": True}
    if u.get_backend_name() == "sqlite":
        if u.database and u.database != ":memory:":
            Path(u.database).parent.mkdir(parents=True, exist_ok=True)
        argumentos["connect_args"] = {"check_same_thread": False}
    return create_engine(url, **argumentos)


def _esperar_o_banco(motor: Engine, tentativas: int = 20, intervalo: float = 3.0) -> None:
    """Cria a tabela; se o banco ainda está subindo (ex.: no Docker, junto com a API), espera
    até um minuto antes de desistir."""
    for tentativa in range(1, tentativas + 1):
        try:
            _metadata.create_all(motor)
            return
        except OperationalError:
            if tentativa == tentativas:
                raise
            log.warning(
                "Aguardando o banco de dados ficar disponível (%d/%d)", tentativa, tentativas
            )
            time.sleep(intervalo)


def _proteger_arquivo(url: str) -> None:
    """SQLite: o arquivo do banco (e a pasta) só para o usuário do sistema que roda a API."""
    u = make_url(url)
    if u.get_backend_name() != "sqlite" or not u.database or u.database == ":memory:":
        return
    arquivo = Path(u.database)
    try:
        arquivo.parent.chmod(0o700)
        for f in arquivo.parent.glob(f"{arquivo.name}*"):  # inclui -wal e -journal
            f.chmod(0o600)
    except OSError:  # Windows ou pasta de outro dono: fica como o sistema operacional decidir
        log.warning("Não deu para restringir o acesso ao arquivo %s", arquivo)


def _id_item(prefixo: str, valor: Any) -> str:
    texto = json.dumps(para_json(valor), sort_keys=True, ensure_ascii=False)
    chave = f"{prefixo}:{texto}"
    if len(chave) > 300:  # chave enorme: um resumo (a chave de verdade vai junto nos dados)
        chave = f"{prefixo}#" + hashlib.sha256(texto.encode()).hexdigest()
    return chave


class ArmazemBanco:
    def __init__(self, url: str, objetos: dict[str, Callable[[], Any]]) -> None:
        """`objetos`: nome → função que devolve o repositório atual (os testes os trocam)."""
        self.motor = criar_motor_banco(url)
        _esperar_o_banco(self.motor)
        _proteger_arquivo(url)
        self._objetos = objetos
        self._trava = threading.Lock()
        # o que está no banco: chave → (impressão do item, resumo do JSON)
        self._salvo: dict[Chave, tuple[Any, str]] = {}
        # itens de lista: coleção → id(objeto) → (objeto, sequência); guarda o objeto para o
        # id não ser reaproveitado por outro enquanto o item é acompanhado
        self._seqs: dict[str, dict[int, tuple[Any, int]]] = {}
        self._prox_seq: dict[str, int] = {}

    def _repos(self) -> dict[str, Any]:
        return {nome: pegar() for nome, pegar in self._objetos.items()}

    # ---------- leitura ----------

    def carregar(self) -> bool:
        """Devolve True se o banco já tinha dados (e eles foram lidos)."""
        with self.motor.connect() as con:
            linhas = con.execute(select(REGISTRO.c.colecao, REGISTRO.c.chave, REGISTRO.c.dados))
            por_colecao: dict[str, list[tuple[str, Any, str]]] = {}
            for colecao, chave, dados in linhas:
                por_colecao.setdefault(colecao, []).append((chave, json.loads(dados), dados))
        if not por_colecao:
            return False
        for nome, repo in self._repos().items():
            for attr in repo._PERSISTIR:
                itens = por_colecao.get(f"{nome}.{attr}")
                if itens is None:
                    continue
                colecao = f"{nome}.{attr}"
                atual = getattr(repo, attr)
                setattr(repo, attr, self._montar(colecao, atual, itens))
                for chave, _dado, texto in itens:
                    self._salvo[(f"{nome}.{attr}", chave)] = (None, _resumo(texto))
        log.info("Dados lidos do banco (%d coleções)", len(por_colecao))
        return True

    def _montar(self, colecao: str, atual: Any, itens: list[tuple[str, Any, str]]) -> Any:
        if isinstance(atual, dict):
            return {de_json(d["k"]): de_json(d["v"]) for _c, d, _t in itens}
        if isinstance(atual, list):
            lista = []
            seqs = self._seqs.setdefault(colecao, {})
            for chave, d, _t in sorted(itens, key=lambda x: x[0]):
                v = de_json(d["v"])
                seq = int(chave.removeprefix("s:"))
                seqs[id(v)] = (v, seq)
                self._prox_seq[colecao] = max(self._prox_seq.get(colecao, 0), seq)
                lista.append(v)
            return lista
        return de_json(itens[0][1]["v"])

    # ---------- gravação ----------

    def salvar(self) -> None:
        with self._trava:
            mudou, atuais = self._diferencas()
            sumiu = [c for c in self._salvo if c not in atuais]
            if not mudou and not sumiu:
                return
            agora = datetime.now(UTC).replace(tzinfo=None)
            with self.motor.begin() as con:
                for (colecao, chave), (_imp, _res, texto) in mudou.items():
                    alterou = con.execute(
                        update(REGISTRO)
                        .where(REGISTRO.c.colecao == colecao, REGISTRO.c.chave == chave)
                        .values(dados=texto, atualizado_em=agora)
                    ).rowcount
                    if not alterou:
                        con.execute(
                            insert(REGISTRO).values(
                                colecao=colecao, chave=chave, dados=texto, atualizado_em=agora
                            )
                        )
                for colecao, chave in sumiu:
                    con.execute(
                        delete(REGISTRO).where(
                            REGISTRO.c.colecao == colecao, REGISTRO.c.chave == chave
                        )
                    )
            for c, (imp, res, _t) in mudou.items():
                self._salvo[c] = (imp, res)
            for c in sumiu:
                del self._salvo[c]

    def _diferencas(
        self, tentativas: int = 3
    ) -> tuple[dict[Chave, tuple[Any, str, str]], set[Chave]]:
        """O que mudou desde a última gravação. Outra requisição pode mexer num dicionário
        enquanto ele é percorrido ("changed size during iteration"): aí tenta de novo."""
        for tentativa in range(tentativas):
            try:
                mudou: dict[Chave, tuple[Any, str, str]] = {}
                atuais: set[Chave] = set()
                for chave, impressao, item in self._itens():
                    atuais.add(chave)
                    salvo = self._salvo.get(chave)
                    if salvo and impressao is not None and salvo[0] == impressao:
                        continue
                    texto = json.dumps(item(), ensure_ascii=False)
                    resumo = _resumo(texto)
                    if salvo and salvo[1] == resumo:
                        if impressao is not None:  # mesmo conteúdo: só guarda a impressão
                            self._salvo[chave] = (impressao, resumo)
                        continue
                    mudou[chave] = (impressao, resumo, texto)
                return mudou, atuais
            except RuntimeError:
                if tentativa == tentativas - 1:
                    raise
        raise AssertionError("inalcançável")

    def _itens(self) -> Iterator[tuple[Chave, Any, Callable[[], dict[str, Any]]]]:
        for nome, repo in self._repos().items():
            for attr in repo._PERSISTIR:
                colecao = f"{nome}.{attr}"
                valor = getattr(repo, attr)
                if isinstance(valor, dict):
                    for k, v in list(valor.items()):
                        yield (colecao, _id_item("k", k)), _impressao(v), _par(k, v)
                elif isinstance(valor, list):
                    seqs = self._seqs.setdefault(colecao, {})
                    presentes = set()
                    for v in list(valor):
                        presentes.add(id(v))
                        acompanhado = seqs.get(id(v))
                        if acompanhado is None or acompanhado[0] is not v:
                            self._prox_seq[colecao] = self._prox_seq.get(colecao, 0) + 1
                            acompanhado = (v, self._prox_seq[colecao])
                            seqs[id(v)] = acompanhado
                        yield (colecao, f"s:{acompanhado[1]:012d}"), _impressao(v), _so(v)
                    for i in [i for i in seqs if i not in presentes]:
                        del seqs[i]
                else:
                    yield (colecao, "v"), None, _so(valor)


def _par(k: Any, v: Any) -> Callable[[], dict[str, Any]]:
    return lambda: {"k": para_json(k), "v": para_json(v)}


def _so(v: Any) -> Callable[[], dict[str, Any]]:
    return lambda: {"v": para_json(v)}


def _impressao(item: Any) -> Any:
    f = getattr(item, "_impressao", None)
    return f() if callable(f) else None


def _resumo(texto: str) -> str:
    return hashlib.sha256(texto.encode()).hexdigest()
