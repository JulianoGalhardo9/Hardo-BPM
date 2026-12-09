"""Logs estruturados em JSON, com o protocolo do pedido quando houver."""

import contextvars
import json
import logging
from datetime import UTC, datetime

protocolo_atual: contextvars.ContextVar[str | None] = contextvars.ContextVar(
    "protocolo_atual", default=None
)


class FormatoJson(logging.Formatter):
    def format(self, record: logging.LogRecord) -> str:
        linha: dict[str, object] = {
            "ts": datetime.now(UTC).isoformat(timespec="milliseconds"),
            "nivel": record.levelname,
            "logger": record.name,
            "msg": record.getMessage(),
            "protocolo": protocolo_atual.get(),
        }
        if record.exc_info:
            linha["erro"] = self.formatException(record.exc_info)
        return json.dumps(linha, ensure_ascii=False)


def configurar_logs(nivel: int = logging.INFO) -> None:
    saida = logging.StreamHandler()
    saida.setFormatter(FormatoJson())
    raiz = logging.getLogger()
    raiz.handlers[:] = [saida]
    raiz.setLevel(nivel)
