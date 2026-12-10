"""Senhas do login próprio: só o resumo (scrypt, com sal) é guardado, nunca a senha.

Também conta as tentativas erradas: depois de algumas seguidas, o login fica travado por um tempo,
para ninguém descobrir a senha tentando várias.
"""

import base64
import hashlib
import hmac
import secrets
import threading
import time

_N, _R, _P = 2**14, 8, 1  # custo do scrypt
TAMANHO_MINIMO = 8
TENTATIVAS = 5  # erradas seguidas antes de travar
TRAVA_SEGUNDOS = 15 * 60


class SenhaFraca(ValueError):
    """Mensagem pronta para a tela."""


def conferir_forca(senha: str) -> None:
    if len(senha) < TAMANHO_MINIMO:
        raise SenhaFraca(f"A senha precisa ter pelo menos {TAMANHO_MINIMO} caracteres.")
    if senha.isdigit() or senha.isalpha():
        raise SenhaFraca("Use letras e números na senha.")


def gerar_resumo(senha: str) -> str:
    sal = secrets.token_bytes(16)
    resumo = hashlib.scrypt(senha.encode(), salt=sal, n=_N, r=_R, p=_P)
    b64 = base64.b64encode
    return f"scrypt${_N}${_R}${_P}${b64(sal).decode()}${b64(resumo).decode()}"


def confere(senha: str, guardado: str | None) -> bool:
    if not guardado:
        return False
    try:
        nome, n, r, p, sal, resumo = guardado.split("$")
        assert nome == "scrypt"
        calculado = hashlib.scrypt(
            senha.encode(), salt=base64.b64decode(sal), n=int(n), r=int(r), p=int(p)
        )
    except (ValueError, AssertionError):
        return False
    return hmac.compare_digest(calculado, base64.b64decode(resumo))


class Tentativas:
    """Tentativas erradas por login (na memória: reiniciar a API zera)."""

    def __init__(self) -> None:
        self._erros: dict[str, tuple[int, float]] = {}  # login → (erros seguidos, travado até)
        self._trava = threading.Lock()

    def travado(self, login: str) -> int:
        """Segundos que faltam para destravar (0 = livre)."""
        with self._trava:
            _erros, ate = self._erros.get(login.lower(), (0, 0.0))
            return max(0, int(ate - time.monotonic()))

    def errou(self, login: str) -> None:
        with self._trava:
            erros, _ate = self._erros.get(login.lower(), (0, 0.0))
            erros += 1
            ate = time.monotonic() + TRAVA_SEGUNDOS if erros >= TENTATIVAS else 0.0
            self._erros[login.lower()] = (0 if ate else erros, ate)

    def acertou(self, login: str) -> None:
        with self._trava:
            self._erros.pop(login.lower(), None)
