"""Armazém: a memória da API gravada num banco (aqui, um SQLite temporário)."""

from datetime import datetime
from pathlib import Path
from typing import Any

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import func, select

from app.api.processos import criar_motor
from app.catalogo.simulado import CatalogoSimulado
from app.infra.acessos import Acesso, LogAcessosMemoria, Resultado
from app.infra.armazem import REGISTRO, ArmazemBanco
from app.infra.avisos import AvisosMemoria
from app.infra.codec import CodecInvalido, de_json, para_json
from app.infra.exemplos import funcoes_exemplo, processos_exemplo
from app.infra.funcoes import RepositorioFuncoesMemoria
from app.infra.processos_memoria import RepositorioProcessosMemoria

FIN = {
    "filial": "101",
    "tipo_reembolso": "avulsa",
    "centro_custo": "0025847",
    "quantidade": "uma",
    "colaborador": "C102",
    "motivo": "Táxi.",
}


def _url(tmp_path: Path) -> str:
    return f"sqlite:///{tmp_path / 'dados' / 'hardo.db'}"


def _linhas(armazem: ArmazemBanco) -> int:
    with armazem.motor.connect() as con:
        return int(con.execute(select(func.count()).select_from(REGISTRO)).scalar_one())


def test_guarda_e_le_de_volta(tmp_path: Path) -> None:
    funcoes = RepositorioFuncoesMemoria(funcoes_exemplo())
    avisos = AvisosMemoria()
    processos = RepositorioProcessosMemoria(processos_exemplo())
    fin = processos.obter("FIN.01")
    assert fin is not None
    inst = processos.nova_instancia(fin, "ana", dict(FIN), datetime.now())
    criar_motor(processos, CatalogoSimulado()).iniciar(fin, inst)
    armazem = ArmazemBanco(
        _url(tmp_path), {"f": lambda: funcoes, "a": lambda: avisos, "p": lambda: processos}
    )
    funcoes.criar("Financeiro", ("ana",), por="admin", tem_subfuncao=True)
    avisos.registrar("ana", "tarefa", "Nova tarefa", "texto", "510001")
    armazem.salvar()

    # "reinicia a API": repositórios novos e vazios, lidos do banco
    funcoes2 = RepositorioFuncoesMemoria([])
    avisos2 = AvisosMemoria()
    processos2 = RepositorioProcessosMemoria([])
    lido = ArmazemBanco(
        _url(tmp_path), {"f": lambda: funcoes2, "a": lambda: avisos2, "p": lambda: processos2}
    ).carregar()
    assert lido
    financeiro = next(f for f in funcoes2.listar() if f.nome == "Financeiro")
    assert financeiro.tem_subfuncao and financeiro.membros == ("ana",)
    assert avisos2.nao_lidos("ana") == 1
    copia = processos2.instancia(inst.protocolo)
    assert copia == inst and copia is not None and copia.tarefa_aberta() is not None
    assert {p.codigo for p in processos2.listar()} == {p.codigo for p in processos.listar()}


def test_so_grava_o_que_mudou(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    processos = RepositorioProcessosMemoria(processos_exemplo())
    fin = processos.obter("FIN.01")
    assert fin is not None
    motor = criar_motor(processos, CatalogoSimulado())
    pedidos = []
    for _ in range(3):
        inst = processos.nova_instancia(fin, "ana", dict(FIN), datetime.now())
        motor.iniciar(fin, inst)
        pedidos.append(inst)
    armazem = ArmazemBanco(_url(tmp_path), {"p": lambda: processos})
    armazem.salvar()

    convertidos: list[Any] = []
    original = para_json

    def contar(obj: Any) -> Any:
        convertidos.append(obj)
        return original(obj)

    monkeypatch.setattr("app.infra.armazem.para_json", contar)
    armazem.salvar()  # nada mudou: nenhum pedido é convertido de novo
    assert not any(type(x).__name__ == "Instancia" for x in convertidos)
    motor.cancelar(fin, pedidos[1], "ana", "Abri por engano")
    armazem.salvar()  # só o pedido cancelado
    assert [x.protocolo for x in convertidos if type(x).__name__ == "Instancia"] == [
        pedidos[1].protocolo
    ]


def test_lista_que_perde_os_mais_antigos_nao_regrava_tudo(tmp_path: Path) -> None:
    log = LogAcessosMemoria(limite=3)
    armazem = ArmazemBanco(_url(tmp_path), {"l": lambda: log})
    for i in range(3):
        log.registrar(Acesso(f"p{i}", "P", Resultado.ENTROU, "Senha", None))
    armazem.salvar()
    log.registrar(Acesso("p3", "P", Resultado.ENTROU, "Senha", None))  # sai o p0
    armazem.salvar()
    assert _linhas(armazem) == 3
    log2 = LogAcessosMemoria(limite=3)
    ArmazemBanco(_url(tmp_path), {"l": lambda: log2}).carregar()
    assert [a.login for a in log2.listar()] == ["p3", "p2", "p1"]


class _MudaDuranteACopia:
    """Simula outra requisição mexendo na memória enquanto o banco é gravado."""

    vezes = 0

    @property
    def _impressao(self) -> None:
        _MudaDuranteACopia.vezes += 1
        if _MudaDuranteACopia.vezes == 1:
            raise RuntimeError("dictionary changed size during iteration")
        return None


class _RepoInstavel:
    _PERSISTIR = ("dados",)

    def __init__(self) -> None:
        self.dados = {"a": 1}

    def __getattribute__(self, nome: str) -> Any:
        if nome == "dados" and _MudaDuranteACopia.vezes == 0:
            _MudaDuranteACopia.vezes += 1
            raise RuntimeError("dictionary changed size during iteration")
        return object.__getattribute__(self, nome)


def test_salvar_tenta_de_novo_se_a_memoria_mudar_durante_a_copia(tmp_path: Path) -> None:
    repo = _RepoInstavel()
    armazem = ArmazemBanco(_url(tmp_path), {"r": lambda: repo})
    armazem.salvar()
    assert _linhas(armazem) == 1 and _MudaDuranteACopia.vezes == 1


def test_codec_nao_reconstroi_classe_de_fora_do_sistema() -> None:
    with pytest.raises(CodecInvalido):
        de_json({"$t": "dc", "c": "os:system", "v": {}})
    with pytest.raises(CodecInvalido):
        de_json({"$t": "model", "c": "app.config:get_settings", "v": {}})


def test_api_reiniciada_continua_com_os_dados(tmp_path: Path) -> None:
    from app.config import Settings, get_settings
    from app.main import create_app

    s = Settings(database_url=_url(tmp_path), _env_file=None)

    def subir() -> TestClient:
        app = create_app(s)
        app.dependency_overrides[get_settings] = lambda: s
        return TestClient(app)

    with subir() as c:
        c.post("/auth/dev-login", json={"login": "ana.ribeiro"})
        r = c.post("/api/processos/FIN.01/solicitacoes", json={"respostas": FIN})
        assert r.status_code == 201
        protocolo = r.json()["protocolo"]
    with subir() as c:  # outra "API", mesmo banco
        c.post("/auth/dev-login", json={"login": "ana.ribeiro"})
        assert c.get(f"/api/pedidos/{protocolo}").json()["status"] == "em_andamento"


def test_arquivo_do_banco_so_para_o_dono(tmp_path: Path) -> None:
    import stat

    ArmazemBanco(_url(tmp_path), {"f": lambda: RepositorioFuncoesMemoria([])})
    arquivo = tmp_path / "dados" / "hardo.db"
    assert stat.S_IMODE(arquivo.stat().st_mode) == 0o600
    assert stat.S_IMODE(arquivo.parent.stat().st_mode) == 0o700


def test_espera_o_banco_ficar_disponivel(monkeypatch: pytest.MonkeyPatch, tmp_path: Path) -> None:
    from sqlalchemy.exc import OperationalError

    from app.infra import armazem

    tentativas = []
    original = armazem._metadata.create_all

    def criar(motor: Any) -> None:
        tentativas.append(1)
        if len(tentativas) < 3:  # o banco ainda subindo
            raise OperationalError("conectar", {}, Exception("connection refused"))
        original(motor)

    monkeypatch.setattr(armazem._metadata, "create_all", criar)
    monkeypatch.setattr("app.infra.armazem.time.sleep", lambda _s: None)
    ArmazemBanco(_url(tmp_path), {"f": lambda: RepositorioFuncoesMemoria([])})
    assert len(tentativas) == 3


def test_comando_de_senha_provisoria_e_admin(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    from app import cli
    from app.api import deps
    from app.config import Settings, get_settings
    from app.infra.senhas import confere
    from app.infra.usuarios import RegistroUsuario
    from app.main import armazem_da_api, preparar_repositorios

    url = _url(tmp_path)
    preparar_repositorios(False)
    deps._repo_memoria.incluir_exemplo(RegistroUsuario(1, "maria@empresa.com", "Maria", None))
    armazem_da_api(url).salvar()
    s = Settings(database_url=url, _env_file=None)
    monkeypatch.setattr(cli, "get_settings", lambda: s)

    assert cli.main(["senha", "ninguem@empresa.com"]) == 1
    assert cli.main(["senha", "maria@empresa.com"]) == 0
    provisoria = capsys.readouterr().out.split(": ")[1].split()[0]
    assert cli.main(["admin", "maria@empresa.com"]) == 0

    preparar_repositorios(False)  # "liga o sistema de novo"
    armazem_da_api(url).carregar()
    maria = deps._repo_memoria.por_credencial("maria@empresa.com")
    assert maria is not None and maria.perfil == "admin" and maria.trocar_senha
    assert confere(provisoria, maria.senha_hash)
    assert cli.main(["outra"]) == 2
    get_settings.cache_clear()
