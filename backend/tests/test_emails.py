from collections.abc import Iterator
from typing import Any
from unittest.mock import patch

import pytest
from fastapi.testclient import TestClient

from app.api.processos import get_repo_processos
from app.config import Settings
from app.infra.email import CaixaEmails, Destinatario, EnviadorEmail
from app.infra.exemplos import processos_exemplo, usuarios_exemplo
from app.infra.processos_memoria import RepositorioProcessosMemoria
from app.infra.usuarios import RepositorioUsuariosMemoria
from tests.test_formularios import COMPLETO
from tests.test_processos import FIN01_AVULSA, entrar, enviar


@pytest.fixture
def repo() -> RepositorioUsuariosMemoria:  # pessoas de exemplo
    return RepositorioUsuariosMemoria(usuarios_exemplo())


@pytest.fixture
def c(cliente: TestClient) -> Iterator[TestClient]:
    procs = RepositorioProcessosMemoria(processos_exemplo())
    cliente.app.dependency_overrides[get_repo_processos] = lambda: procs  # type: ignore[attr-defined]
    entrar(cliente, "ana.ribeiro")
    yield cliente


def _emails(c: TestClient) -> list[dict[str, Any]]:
    entrar(c, "admin")
    r = c.get("/api/admin/emails")
    assert r.status_code == 200
    return list(r.json()["emails"])


def _para(e: dict[str, Any]) -> list[str]:
    return [d["nome"] for d in e["para"]]


def test_so_admin_ve_os_emails(c: TestClient) -> None:
    assert c.get("/api/admin/emails").status_code == 403
    entrar(c, "admin")
    corpo = c.get("/api/admin/emails").json()
    assert corpo["config"]["smtp"] is False and corpo["emails"] == []


def test_tarefa_nova_e_aprovado_ate_concluir(c: TestClient) -> None:
    protocolo = enviar(c, "FIN.01", FIN01_AVULSA)
    emails = _emails(c)
    assert len(emails) == 1
    tarefa = emails[0]
    assert tarefa["assunto"].startswith("Nova tarefa") and protocolo in tarefa["assunto"]
    assert _para(tarefa) == ["Bruno Costa"]
    assert tarefa["link"] == f"/tarefas/{protocolo}"
    assert tarefa["situacao"] == "simulado"  # sem SMTP configurado nada sai

    entrar(c, "bruno.costa")
    t = c.get("/api/tarefas/minhas").json()[0]
    c.post(
        f"/api/tarefas/{t['id']}/decisao",
        json={"decisao": "aprovado", "observacao": "Ok", "versao": t["versao"]},
    )
    emails = _emails(c)
    assert len(emails) == 2  # um e-mail só por ação, mesmo aprovando e concluindo
    fim = emails[0]
    assert fim["assunto"] == f"Pedido concluído · #{protocolo}"
    assert _para(fim) == ["Ana Ribeiro"] and "Bruno Costa" in fim["texto"]


def test_reprovado_vai_com_o_motivo(c: TestClient) -> None:
    protocolo = enviar(c, "FIN.01", FIN01_AVULSA)
    entrar(c, "bruno.costa")
    t = c.get("/api/tarefas/minhas").json()[0]
    c.post(
        f"/api/tarefas/{t['id']}/decisao",
        json={"decisao": "reprovado", "observacao": "Sem cupom", "versao": t["versao"]},
    )
    e = _emails(c)[0]
    assert e["assunto"] == f"Pedido reprovado · #{protocolo}"
    assert _para(e) == ["Ana Ribeiro"] and "Sem cupom" in e["texto"]


def test_concluido_sozinho_avisa_quem_pediu(c: TestClient) -> None:
    protocolo = enviar(c, "TI.01", COMPLETO)
    e = _emails(c)[0]
    assert e["assunto"] == f"Pedido concluído · #{protocolo}"
    assert _para(e) == ["Ana Ribeiro"]


def test_cancelado_avisa_quem_estava_com_a_tarefa(c: TestClient) -> None:
    protocolo = enviar(c, "FIN.01", FIN01_AVULSA)
    c.post(f"/api/pedidos/{protocolo}/cancelar", json={"motivo": "Abri por engano"})
    e = _emails(c)[0]
    assert e["assunto"] == f"Pedido cancelado · #{protocolo}"
    assert _para(e) == ["Bruno Costa"]  # quem cancelou não recebe
    assert "Abri por engano" in e["texto"]


def test_erro_de_automacao_sem_motivo_tecnico(c: TestClient) -> None:
    protocolo = enviar(c, "FIN.01", {**FIN01_AVULSA, "colaborador": "C101"})
    entrar(c, "bruno.costa")
    t = c.get("/api/tarefas/minhas").json()[0]
    c.post(f"/api/tarefas/{t['id']}/decisao", json={"decisao": "aprovado", "versao": 1})
    emails = _emails(c)
    erro = next(e for e in emails if "erro" in e["assunto"])
    assert _para(erro) == ["Ana Ribeiro"] and protocolo in erro["texto"]
    assert "C101" not in erro["texto"]
    assert not any(e["assunto"].startswith("Pedido concluído") for e in emails)


def _enviador(**config: Any) -> tuple[EnviadorEmail, CaixaEmails]:
    caixa = CaixaEmails()
    s = Settings(_env_file=None, **config)
    return EnviadorEmail(lambda: caixa, lambda: s, em_segundo_plano=False), caixa


def test_smtp_envia_e_desvia_para_a_caixa_de_teste() -> None:
    enviador, _ = _enviador(smtp_servidor="smtp.exemplo", email_desvio="teste@exemplo.com")
    with patch("app.infra.email.smtplib.SMTP") as smtp:
        conexao = smtp.return_value
        e = enviador.enviar(
            [Destinatario("Ana", "ana@exemplo.com"), Destinatario("Sem", None)],
            "Assunto",
            "Texto",
            link="/pedidos/X",
        )
    assert e.situacao == "enviado" and e.desviado_para == "teste@exemplo.com"
    msg = conexao.send_message.call_args.args[0]
    assert msg["To"] == "teste@exemplo.com"
    assert msg["Subject"] == "[para: ana@exemplo.com] Assunto"
    conexao.starttls.assert_called_once()


def test_smtp_com_falha_fica_registrado() -> None:
    enviador, caixa = _enviador(smtp_servidor="smtp.exemplo")
    with patch("app.infra.email.smtplib.SMTP", side_effect=OSError("recusado")):
        e = enviador.enviar([Destinatario("Ana", "ana@exemplo.com")], "A", "T")
    assert e.situacao == "erro" and "recusado" in (e.erro or "")
    assert caixa.listar()[0] is e


def test_sem_email_cadastrado_nao_envia() -> None:
    enviador, _ = _enviador(smtp_servidor="smtp.exemplo")
    with patch("app.infra.email.smtplib.SMTP") as smtp:
        e = enviador.enviar([Destinatario("Ana", None)], "A", "T")
    assert e.situacao == "sem_destinatario"
    smtp.assert_not_called()
