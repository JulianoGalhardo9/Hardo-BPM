"""Usuários: dados do login, registro no sistema, acesso (usuário comum ou admin) e subfunção.

A subfunção são as lojas a que a pessoa tem acesso: marcas inteiras e lojas avulsas.
"""

from dataclasses import dataclass, field, replace
from datetime import UTC, datetime
from enum import StrEnum
from typing import Protocol


def agora() -> datetime:
    return datetime.now(UTC)


@dataclass(frozen=True)
class PerfilExterno:
    """O que o provedor de identidade diz sobre a pessoa no login."""

    login: str
    nome: str
    email: str | None
    grupos: tuple[str, ...]


class Perfil(StrEnum):
    USUARIO = "usuario"
    ADMIN = "admin"


@dataclass
class RegistroUsuario:
    id: int
    login: str
    nome: str
    email: str | None
    perfil: str = Perfil.USUARIO  # definido na tela Usuários (admin também vem do AD)
    marcas: tuple[str, ...] = ()  # subfunção: marcas inteiras (todas as lojas delas)
    lojas: tuple[str, ...] = ()  # subfunção: lojas avulsas, além das marcas
    grupos: tuple[str, ...] = ()
    criado_em: datetime = field(default_factory=agora)
    cadastrado_por: str | None = None  # None = entrou sozinho pelo login
    ultimo_login_em: datetime | None = None
    ativo: bool = True  # False = acesso removido na tela Usuários
    # login com senha: só o resumo (ver senhas.py); None = entra só pelo login corporativo
    senha_hash: str | None = None
    trocar_senha: bool = False  # senha provisória (definida por um admin): troca no 1º acesso

    def eh_admin(self, grupo_dev: str) -> bool:
        return self.ativo and (self.perfil == Perfil.ADMIN or grupo_dev in self.grupos)

    def perfil_efetivo(self, grupo_dev: str) -> str:
        return Perfil.ADMIN if self.eh_admin(grupo_dev) else self.perfil


@dataclass(frozen=True)
class EventoUsuario:
    em: datetime
    por: str
    alvo: str
    # "cadastrou", "mudou_perfil", "mudou_subfuncao", "removeu", "apagou" ou "definiu_senha"
    acao: str
    perfil: str
    marcas: tuple[str, ...] = ()
    lojas: tuple[str, ...] = ()


class RegraUsuarioViolada(Exception):
    """Operação recusada por uma regra de negócio (mensagem pronta para a tela)."""


class UsuarioNaoEncontrado(Exception):
    pass


class AcessoRemovido(Exception):
    """A pessoa teve o acesso removido por um admin e não entra mais."""


class RepositorioUsuarios(Protocol):
    def sincronizar(self, perfil: PerfilExterno) -> RegistroUsuario:
        """Grava ou atualiza o usuário no login e devolve o registro."""
        ...

    def listar(self) -> list[RegistroUsuario]: ...

    def cadastrar(
        self, email: str, perfil: str, marcas: tuple[str, ...], lojas: tuple[str, ...], por: str
    ) -> RegistroUsuario: ...

    def definir_perfil(
        self, usuario_id: int, perfil: str, por: str, grupo_dev: str
    ) -> RegistroUsuario: ...

    def definir_subfuncao(
        self, usuario_id: int, marcas: tuple[str, ...], lojas: tuple[str, ...], por: str
    ) -> RegistroUsuario:
        """Troca as lojas (marcas inteiras e avulsas) a que a pessoa tem acesso."""
        ...

    def remover(self, usuario_id: int, por: str, grupo_dev: str) -> RegistroUsuario:
        """Tira o acesso (o registro fica, para o histórico dos pedidos)."""
        ...

    def apagar(self, usuario_id: int, por: str, grupo_dev: str) -> RegistroUsuario:
        """Apaga de vez (só para quem não tem pedidos; quem chama confere)."""
        ...

    def historico(self) -> list[EventoUsuario]: ...

    def ativo(self, usuario_id: int) -> bool:
        """A pessoa ainda pode usar o sistema (conferido a cada chamada, não só no login)."""
        ...

    def por_credencial(self, identificador: str) -> RegistroUsuario | None:
        """Quem tem esse login ou e-mail (para o login com senha)."""
        ...

    def obter(self, usuario_id: int) -> RegistroUsuario | None: ...

    def definir_senha(
        self, usuario_id: int, senha_hash: str, provisoria: bool, por: str
    ) -> RegistroUsuario: ...

    def tem_admin(self, grupo_dev: str) -> bool: ...

    def criar_primeiro_admin(self, nome: str, email: str, senha_hash: str) -> RegistroUsuario:
        """Instalação nova: o primeiro admin, com senha (só enquanto não há nenhum admin)."""
        ...


def _conferir_perfil(perfil: str) -> None:
    if perfil not in set(Perfil):
        raise RegraUsuarioViolada("Acesso inválido: escolha Usuário comum ou Admin.")


def _ordenar(itens: tuple[str, ...]) -> tuple[str, ...]:
    return tuple(sorted(set(itens)))


class RepositorioUsuariosMemoria:
    """Usuários na memória da API (gravados no banco pelo armazém, ver `armazem.py`)."""

    _PERSISTIR = ("_usuarios", "_eventos")  # o que vai para o banco

    def __init__(self, iniciais: list[RegistroUsuario] | None = None) -> None:
        self._usuarios: dict[int, RegistroUsuario] = {}
        self._eventos: list[EventoUsuario] = []
        for r in iniciais or []:
            self._usuarios[r.id] = r

    def _proximo_id(self) -> int:
        return max(self._usuarios, default=0) + 1

    def ativo(self, usuario_id: int) -> bool:
        r = self._usuarios.get(usuario_id)
        return r is not None and r.ativo

    def obter(self, usuario_id: int) -> RegistroUsuario | None:
        return self._usuarios.get(usuario_id)

    def por_credencial(self, identificador: str) -> RegistroUsuario | None:
        chave = identificador.strip().lower()
        return self._buscar(chave, chave) if chave else None

    def definir_senha(
        self, usuario_id: int, senha_hash: str, provisoria: bool, por: str
    ) -> RegistroUsuario:
        r = self._ativo(usuario_id)
        r.senha_hash = senha_hash
        r.trocar_senha = provisoria
        if por != r.login:  # um admin definiu: fica no histórico (a própria troca, não)
            self._registrar(por, r.login, "definiu_senha", r.perfil, (), ())
        return r

    def tem_admin(self, grupo_dev: str) -> bool:
        return any(u.eh_admin(grupo_dev) for u in self._usuarios.values())

    def criar_primeiro_admin(self, nome: str, email: str, senha_hash: str) -> RegistroUsuario:
        email = email.strip().lower()
        if any(u.perfil == Perfil.ADMIN and u.ativo for u in self._usuarios.values()):
            raise RegraUsuarioViolada("O sistema já tem um admin: entre com ele.")
        if self._buscar(email, email):
            raise RegraUsuarioViolada(f"{email} já está cadastrado.")
        r = RegistroUsuario(
            id=self._proximo_id(),
            login=email,
            nome=nome.strip() or email,
            email=email,
            perfil=Perfil.ADMIN,
            senha_hash=senha_hash,
            cadastrado_por="instalação",
        )
        self._usuarios[r.id] = r
        self._registrar("instalação", email, "cadastrou", Perfil.ADMIN, (), ())
        return r

    def incluir_exemplo(self, r: RegistroUsuario) -> None:
        """Pessoa de exemplo nova (ver `completar_exemplos`), com o próximo id livre."""
        self._usuarios[self._proximo_id()] = replace(r, id=self._proximo_id())

    def _buscar(self, login: str, email: str | None) -> RegistroUsuario | None:
        chaves = {login.lower()} | ({email.lower()} if email else set())
        for r in self._usuarios.values():
            if r.login.lower() in chaves or (r.email and r.email.lower() in chaves):
                return r
        return None

    def sincronizar(self, perfil: PerfilExterno) -> RegistroUsuario:
        r = self._buscar(perfil.login, perfil.email)
        if r is not None and not r.ativo:
            raise AcessoRemovido
        if r is None:
            r = RegistroUsuario(
                id=self._proximo_id(), login=perfil.login, nome=perfil.nome, email=perfil.email
            )
            self._usuarios[r.id] = r
        elif r.cadastrado_por and r.nome == r.login:
            r.nome = perfil.nome  # cadastrado só pelo e-mail: ganha o nome no 1º login
        r.grupos = perfil.grupos
        r.email = r.email or perfil.email
        r.ultimo_login_em = agora()
        return r

    def listar(self) -> list[RegistroUsuario]:
        """Só quem tem acesso (os removidos ficam guardados, fora da lista)."""
        ativos = (r for r in self._usuarios.values() if r.ativo)
        return sorted(ativos, key=lambda r: r.nome.lower())

    def cadastrar(
        self, email: str, perfil: str, marcas: tuple[str, ...], lojas: tuple[str, ...], por: str
    ) -> RegistroUsuario:
        email = email.strip().lower()
        existente = self._buscar(email, email)
        if existente and existente.ativo:
            raise RegraUsuarioViolada(f"{email} já está cadastrado.")
        _conferir_perfil(perfil)
        marcas, lojas = _ordenar(marcas), _ordenar(lojas)
        if existente:  # tinha sido removido: volta com a função escolhida agora
            existente.ativo = True
            existente.perfil, existente.marcas, existente.lojas = perfil, marcas, lojas
            existente.cadastrado_por = por
            self._registrar(por, existente.login, "cadastrou", perfil, marcas, lojas)
            return existente
        r = RegistroUsuario(
            id=self._proximo_id(),
            login=email,
            nome=email,
            email=email,
            perfil=perfil,
            marcas=marcas,
            lojas=lojas,
            cadastrado_por=por,
        )
        self._usuarios[r.id] = r
        self._registrar(por, email, "cadastrou", perfil, marcas, lojas)
        return r

    def _ativo(self, usuario_id: int) -> RegistroUsuario:
        r = self._usuarios.get(usuario_id)
        if r is None or not r.ativo:
            raise UsuarioNaoEncontrado
        return r

    def definir_subfuncao(
        self, usuario_id: int, marcas: tuple[str, ...], lojas: tuple[str, ...], por: str
    ) -> RegistroUsuario:
        r = self._ativo(usuario_id)
        marcas, lojas = _ordenar(marcas), _ordenar(lojas)
        if (r.marcas, r.lojas) == (marcas, lojas):
            return r
        r.marcas, r.lojas = marcas, lojas
        self._registrar(por, r.login, "mudou_subfuncao", r.perfil, marcas, lojas)
        return r

    def definir_perfil(
        self, usuario_id: int, perfil: str, por: str, grupo_dev: str
    ) -> RegistroUsuario:
        r = self._ativo(usuario_id)
        _conferir_perfil(perfil)
        if r.perfil == perfil:
            return r
        deixa_de_ser_admin = r.eh_admin(grupo_dev) and perfil != Perfil.ADMIN
        if deixa_de_ser_admin:
            if r.login == por:
                raise RegraUsuarioViolada("Você não pode tirar o seu próprio acesso de admin.")
            if grupo_dev in r.grupos:
                raise RegraUsuarioViolada(
                    f"{r.nome} é admin pelo grupo {grupo_dev} do AD; tire pelo AD."
                )
            outros = [u for u in self._usuarios.values() if u.id != r.id and u.eh_admin(grupo_dev)]
            if not outros:
                raise RegraUsuarioViolada("O sistema precisa de pelo menos um admin.")
        r.perfil = perfil
        self._registrar(por, r.login, "mudou_perfil", perfil, (), ())
        return r

    def remover(self, usuario_id: int, por: str, grupo_dev: str) -> RegistroUsuario:
        r = self._pode_tirar(usuario_id, por, grupo_dev)
        r.ativo = False
        self._registrar(por, r.login, "removeu", r.perfil, (), ())
        return r

    def apagar(self, usuario_id: int, por: str, grupo_dev: str) -> RegistroUsuario:
        r = self._pode_tirar(usuario_id, por, grupo_dev, "apagar a sua própria conta")
        del self._usuarios[usuario_id]
        self._registrar(por, r.login, "apagou", r.perfil, (), ())
        return r

    def _pode_tirar(
        self,
        usuario_id: int,
        por: str,
        grupo_dev: str,
        proprio: str = "remover o seu próprio acesso",
    ) -> RegistroUsuario:
        """Regras para remover ou apagar: não a si mesmo, nem admin do AD, nem o último admin."""
        r = self._usuarios.get(usuario_id)
        if r is None or not r.ativo:
            raise UsuarioNaoEncontrado
        if r.login == por:
            raise RegraUsuarioViolada(f"Você não pode {proprio}.")
        if grupo_dev in r.grupos:
            raise RegraUsuarioViolada(
                f"{r.nome} é admin pelo grupo {grupo_dev} do AD; tire pelo AD."
            )
        if r.eh_admin(grupo_dev) and not any(
            u.id != r.id and u.eh_admin(grupo_dev) for u in self._usuarios.values()
        ):
            raise RegraUsuarioViolada("O sistema precisa de pelo menos um admin.")
        return r

    def historico(self) -> list[EventoUsuario]:
        return list(reversed(self._eventos))

    def _registrar(
        self,
        por: str,
        alvo: str,
        acao: str,
        perfil: str,
        marcas: tuple[str, ...],
        lojas: tuple[str, ...],
    ) -> None:
        self._eventos.append(
            EventoUsuario(agora(), por, alvo, acao, perfil, marcas=marcas, lojas=lojas)
        )
