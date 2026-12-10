"""Converte os objetos guardados na memória em JSON e de volta (sem pickle).

Cada tipo que o JSON não tem (data, bytes, tupla, dataclass, modelo Pydantic, enum) vira um
objeto com a marca `$t`. Na volta, só são reconstruídas classes do próprio sistema (módulos
`app.`), e sem chamar código delas além do construtor do modelo: um registro alterado no banco
não consegue executar nada.
"""

import base64
import dataclasses
import importlib
from datetime import date, datetime, time
from enum import Enum
from typing import Any

from pydantic import BaseModel

MARCA = "$t"


class CodecInvalido(ValueError):
    pass


def _caminho(cls: type) -> str:
    return f"{cls.__module__}:{cls.__qualname__}"


def _classe(caminho: str) -> type:
    modulo, _, nome = caminho.partition(":")
    if not modulo.startswith("app.") or not nome:
        raise CodecInvalido(f"classe fora do sistema: {caminho}")
    alvo: Any = importlib.import_module(modulo)
    for parte in nome.split("."):
        alvo = getattr(alvo, parte)
    if not isinstance(alvo, type) or not (
        dataclasses.is_dataclass(alvo) or issubclass(alvo, (BaseModel, Enum))
    ):
        raise CodecInvalido(f"tipo não permitido: {caminho}")
    return alvo


def para_json(obj: Any) -> Any:
    if obj is None or isinstance(obj, bool | int | float) and not isinstance(obj, Enum):
        return obj
    if isinstance(obj, Enum):
        return {MARCA: "enum", "c": _caminho(type(obj)), "v": obj.value}
    if isinstance(obj, str):
        return obj
    if isinstance(obj, datetime):
        return {MARCA: "datetime", "v": obj.isoformat()}
    if isinstance(obj, date):
        return {MARCA: "date", "v": obj.isoformat()}
    if isinstance(obj, time):
        return {MARCA: "time", "v": obj.isoformat()}
    if isinstance(obj, bytes):
        return {MARCA: "bytes", "v": base64.b64encode(obj).decode("ascii")}
    if isinstance(obj, tuple):
        return {MARCA: "tuple", "v": [para_json(x) for x in obj]}
    if isinstance(obj, set | frozenset):
        return {MARCA: "set", "v": [para_json(x) for x in obj]}
    if isinstance(obj, list):
        return [para_json(x) for x in obj]
    if isinstance(obj, dict):
        if all(isinstance(k, str) for k in obj) and MARCA not in obj:
            return {k: para_json(v) for k, v in obj.items()}
        return {MARCA: "dict", "v": [[para_json(k), para_json(v)] for k, v in obj.items()]}
    if isinstance(obj, BaseModel):
        return {
            MARCA: "model",
            "c": _caminho(type(obj)),
            "v": obj.model_dump(mode="json", by_alias=True),
        }
    if dataclasses.is_dataclass(obj) and not isinstance(obj, type):
        campos = {f.name: para_json(getattr(obj, f.name)) for f in dataclasses.fields(obj)}
        return {MARCA: "dc", "c": _caminho(type(obj)), "v": campos}
    raise CodecInvalido(f"não sei guardar {type(obj).__name__}")


def de_json(dado: Any) -> Any:
    if isinstance(dado, list):
        return [de_json(x) for x in dado]
    if not isinstance(dado, dict):
        return dado
    tipo = dado.get(MARCA)
    if tipo is None:
        return {k: de_json(v) for k, v in dado.items()}
    valor: Any = dado.get("v")
    match tipo:
        case "datetime":
            return datetime.fromisoformat(valor)
        case "date":
            return date.fromisoformat(valor)
        case "time":
            return time.fromisoformat(valor)
        case "bytes":
            return base64.b64decode(valor)
        case "tuple":
            return tuple(de_json(x) for x in valor)
        case "set":
            return {de_json(x) for x in valor}
        case "dict":
            return {de_json(k): de_json(v) for k, v in valor}
        case "enum":
            return _classe(dado["c"])(valor)
        case "model":
            cls = _classe(dado["c"])
            assert issubclass(cls, BaseModel)
            return cls.model_validate(valor)
        case "dc":
            return _dataclass(_classe(dado["c"]), valor)
    raise CodecInvalido(f"marca desconhecida: {tipo}")


def _dataclass(cls: type, valores: dict[str, Any]) -> Any:
    """Monta a dataclass campo a campo (sem __init__ nem __post_init__). Campo novo na classe
    ganha o valor padrão; campo que saiu da classe é ignorado."""
    obj: Any = object.__new__(cls)
    for f in dataclasses.fields(cls):
        if f.name in valores:
            v = de_json(valores[f.name])
        elif f.default is not dataclasses.MISSING:
            v = f.default
        elif f.default_factory is not dataclasses.MISSING:
            v = f.default_factory()
        else:
            raise CodecInvalido(f"{cls.__name__}: falta o campo {f.name}")
        object.__setattr__(obj, f.name, v)
    return obj
