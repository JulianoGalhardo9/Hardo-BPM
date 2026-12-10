"""E-mail do sistema: a implementação "por e-mail" do Notificador.

Com `BPM_SMTP_SERVIDOR` o e-mail sai pelo SMTP; sem ele fica só registrado (simulado). Todo
e-mail, enviado ou não, fica em Administração › E-mails. O envio roda numa thread à parte, para
a tela não esperar o servidor de e-mail. No MVP o registro vira uma tabela do schema `bpm`.
"""

import html
import logging
import smtplib
import ssl
import threading
from collections.abc import Callable
from dataclasses import dataclass, field
from datetime import UTC, datetime
from email.message import EmailMessage
from email.utils import formataddr, parseaddr

from app.config import Settings

log = logging.getLogger(__name__)

TEMPO_LIMITE_SMTP = 20  # segundos


def agora() -> datetime:
    return datetime.now(UTC)


@dataclass(frozen=True)
class Destinatario:
    nome: str
    email: str | None  # sem e-mail cadastrado: aparece na lista, mas não recebe


@dataclass
class Email:
    id: int
    para: list[Destinatario]
    assunto: str
    texto: str
    protocolo: str | None = None  # pedido ou código do processo a que o e-mail se refere
    link: str | None = None  # caminho na tela, ex.: /pedidos/FIN01-000012
    em: datetime = field(default_factory=agora)
    # simulado (sem SMTP), enviando, enviado, erro ou sem_destinatario
    situacao: str = "simulado"
    erro: str | None = None
    desviado_para: str | None = None

    def _impressao(self) -> tuple[str, str | None]:
        return (self.situacao, self.erro)  # só a situação do envio muda


class CaixaEmails:
    """Todos os e-mails do sistema, do mais novo para o mais antigo."""

    _PERSISTIR = ("_emails",)  # o que vai para o banco

    def __init__(self) -> None:
        self._emails: list[Email] = []
        self._trava = threading.Lock()

    def novo(self, **dados: object) -> Email:
        with self._trava:
            proximo = max((e.id for e in self._emails), default=0) + 1
            e = Email(id=proximo, **dados)  # type: ignore[arg-type]
            self._emails.append(e)
            return e

    def listar(self, limite: int = 500) -> list[Email]:
        return list(reversed(self._emails))[:limite]

    def obter(self, email_id: int) -> Email | None:
        return next((e for e in self._emails if e.id == email_id), None)


def _html(assunto: str, texto: str, link: str | None) -> str:
    paragrafos = "".join(
        f'<p style="margin:0 0 12px">{html.escape(p).replace(chr(10), "<br>")}</p>'
        for p in texto.split("\n\n")
        if p.strip()
    )
    botao = (
        f'<p style="margin:20px 0 0"><a href="{html.escape(link, quote=True)}" '
        'style="background:#4f46e5;color:#fff;text-decoration:none;padding:10px 18px;'
        'border-radius:8px;font-weight:600;display:inline-block">Abrir no Hardo BPM</a></p>'
        if link
        else ""
    )
    return (
        '<div style="font-family:Inter,Segoe UI,Arial,sans-serif;background:#f4f4f5;padding:24px">'
        '<div style="max-width:560px;margin:0 auto;background:#fff;border:1px solid #e4e4e7;'
        'border-radius:12px;padding:24px;color:#18181b;font-size:14px;line-height:1.5">'
        f'<h1 style="font-size:18px;margin:0 0 16px">{html.escape(assunto)}</h1>'
        f"{paragrafos}{botao}"
        '<p style="margin:24px 0 0;color:#71717a;font-size:12px">'
        "E-mail automático do Hardo BPM. Não responda.</p></div></div>"
    )


class EnviadorEmail:
    def __init__(
        self,
        caixa: Callable[[], CaixaEmails],
        settings: Callable[[], Settings],
        em_segundo_plano: bool = True,
    ) -> None:
        self._caixa = caixa
        self._settings = settings
        self._em_segundo_plano = em_segundo_plano

    def enviar(
        self,
        para: list[Destinatario],
        assunto: str,
        texto: str,
        protocolo: str | None = None,
        link: str | None = None,
    ) -> Email:
        s = self._settings()
        vistos: set[str] = set()
        unicos = []
        for d in para:  # sem repetir a mesma pessoa
            chave = (d.email or d.nome).lower()
            if chave not in vistos:
                vistos.add(chave)
                unicos.append(d)
        enderecos = [d.email for d in unicos if d.email and "@" in parseaddr(d.email)[1]]
        situacao = "simulado"
        if not enderecos:
            situacao = "sem_destinatario"
        elif s.smtp_servidor:
            situacao = "enviando"
        email = self._caixa().novo(
            para=unicos,
            assunto=assunto,
            texto=texto,
            protocolo=protocolo,
            link=link,
            situacao=situacao,
            desviado_para=s.email_desvio if situacao == "enviando" and s.email_desvio else None,
        )
        if situacao == "enviando":
            if self._em_segundo_plano:
                threading.Thread(target=self._smtp, args=(email, s), daemon=True).start()
            else:
                self._smtp(email, s)
        return email

    def _smtp(self, email: Email, s: Settings) -> None:
        assert s.smtp_servidor
        destinos = [formataddr((d.nome, d.email)) for d in email.para if d.email]
        assunto = email.assunto
        if email.desviado_para:
            destinos = [email.desviado_para]
            assunto = f"[para: {', '.join(d.email for d in email.para if d.email)}] {assunto}"
        link = f"{s.url_sistema.rstrip('/')}{email.link}" if email.link else None
        msg = EmailMessage()
        msg["From"] = s.smtp_remetente
        msg["To"] = ", ".join(destinos)
        msg["Subject"] = assunto
        msg.set_content(email.texto + (f"\n\nAbrir no Hardo BPM: {link}" if link else ""))
        msg.add_alternative(_html(email.assunto, email.texto, link), subtype="html")
        try:
            contexto = ssl.create_default_context()
            if s.smtp_seguranca == "ssl":
                conexao: smtplib.SMTP = smtplib.SMTP_SSL(
                    s.smtp_servidor, s.smtp_porta, timeout=TEMPO_LIMITE_SMTP, context=contexto
                )
            else:
                conexao = smtplib.SMTP(s.smtp_servidor, s.smtp_porta, timeout=TEMPO_LIMITE_SMTP)
            with conexao:
                if s.smtp_seguranca == "starttls":
                    conexao.starttls(context=contexto)
                if s.smtp_usuario and s.smtp_senha:
                    conexao.login(s.smtp_usuario, s.smtp_senha.get_secret_value())
                conexao.send_message(msg)
            email.situacao = "enviado"
        except Exception as erro:  # o motivo fica para a TI na tela de e-mails
            log.exception("Falha ao enviar o e-mail %s", email.id)
            email.situacao = "erro"
            email.erro = f"{type(erro).__name__}: {erro}"[:500]
