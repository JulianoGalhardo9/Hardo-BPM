import { AlertTriangle, CheckCircle2, CircleDashed, ExternalLink, Loader2, MailX, Search } from "lucide-react";
import { useEffect, useMemo, useState } from "react";
import { Link } from "react-router-dom";
import { api, type EmailEnviado, type EmailsAdmin } from "@/api";
import { Card, Input, Skeleton } from "@/components/ui/basicos";
import { Segmentado } from "@/components/ui/escolhas";
import { Dialog, SheetContent } from "@/components/ui/sobreposicoes";
import { cn } from "@/lib/utils";

const formatoData = new Intl.DateTimeFormat("pt-BR", { dateStyle: "short", timeStyle: "short" });

const SITUACAO: Record<EmailEnviado["situacao"], { rotulo: string; icone: typeof CheckCircle2; cor: string }> = {
  enviado: { rotulo: "Enviado", icone: CheckCircle2, cor: "bg-emerald-50 text-emerald-700 ring-emerald-200" },
  enviando: { rotulo: "Enviando", icone: Loader2, cor: "bg-indigo-50 text-indigo-700 ring-indigo-200" },
  simulado: { rotulo: "Simulado", icone: CircleDashed, cor: "bg-zinc-100 text-zinc-700 ring-zinc-200" },
  erro: { rotulo: "Erro", icone: AlertTriangle, cor: "bg-red-50 text-red-700 ring-red-200" },
  sem_destinatario: { rotulo: "Sem e-mail", icone: MailX, cor: "bg-amber-50 text-amber-800 ring-amber-200" },
};

type Filtro = "todos" | "erro";

function Selo({ situacao }: { situacao: EmailEnviado["situacao"] }) {
  const s = SITUACAO[situacao];
  const Icone = s.icone;
  return (
    <span className={cn("inline-flex items-center gap-1.5 rounded-md px-2 py-0.5 text-xs font-semibold whitespace-nowrap ring-1", s.cor)}>
      <Icone className={cn("size-3.5", situacao === "enviando" && "animate-spin")} /> {s.rotulo}
    </span>
  );
}

const destinos = (e: EmailEnviado) => e.para.map((d) => d.nome).join(", ");

/** Administração › E-mails: tudo o que o sistema mandou (ou mandaria, sem SMTP). */
export default function Emails() {
  const [dados, setDados] = useState<EmailsAdmin | null>(null);
  const [erro, setErro] = useState<string | null>(null);
  const [busca, setBusca] = useState("");
  const [filtro, setFiltro] = useState<Filtro>("todos");
  const [aberto, setAberto] = useState<EmailEnviado | null>(null);

  useEffect(() => {
    const carregar = () => api.emails().then(setDados).catch((e: Error) => setErro(e.message));
    carregar();
    const id = window.setInterval(carregar, 15000);
    return () => window.clearInterval(id);
  }, []);

  const emails = dados?.emails ?? [];
  const problemas = (e: EmailEnviado) => e.situacao === "erro" || e.situacao === "sem_destinatario";
  const visiveis = useMemo(() => {
    const termo = busca.trim().toLowerCase();
    return emails.filter(
      (e) =>
        (filtro === "todos" || problemas(e)) &&
        (!termo || `${e.assunto} ${destinos(e)} ${e.para.map((d) => d.email ?? "").join(" ")} ${e.protocolo ?? ""}`.toLowerCase().includes(termo)),
    );
  }, [emails, filtro, busca]);

  const config = dados?.config;

  return (
    <div className="flex flex-col gap-6">
      <div className="flex flex-wrap items-end justify-between gap-3">
        <h1 className="text-4xl">E-mails</h1>
        {config && (
          <span
            className={cn(
              "inline-flex items-center gap-2 rounded-full px-3 py-1 text-xs font-semibold ring-1",
              config.smtp ? "bg-emerald-50 text-emerald-700 ring-emerald-200" : "bg-zinc-100 text-zinc-700 ring-zinc-200",
            )}
          >
            <span className={cn("size-2 rounded-full", config.smtp ? "bg-emerald-500" : "bg-zinc-400")} />
            {config.smtp ? `SMTP ${config.servidor}` : "Simulado: sem servidor SMTP"}
            {config.smtp && config.desvio && <span className="font-normal">· tudo vai para {config.desvio}</span>}
          </span>
        )}
      </div>

      {erro && <p className="aviso-erro">{erro}</p>}

      <Card className="gap-5 p-0">
        <div className="flex flex-wrap items-center justify-between gap-3 border-b border-border px-6 py-4">
          <Segmentado<Filtro>
            rotulo="Filtrar e-mails"
            valor={filtro}
            aoMudar={setFiltro}
            opcoes={[
              { valor: "todos", rotulo: "Todos", contagem: emails.length },
              { valor: "erro", rotulo: "Com problema", contagem: emails.filter(problemas).length },
            ]}
          />
          <div className="relative w-full sm:w-72">
            <Search className="pointer-events-none absolute top-1/2 left-3 size-4 -translate-y-1/2 text-muted-foreground" />
            <Input aria-label="Buscar e-mail" placeholder="Buscar por assunto, pessoa ou protocolo" className="pl-9" value={busca} onChange={(e) => setBusca(e.target.value)} />
          </div>
        </div>

        <div className="overflow-x-auto px-2 pb-2">
          <table className="w-full text-sm">
            <thead>
              <tr className="text-left text-[11px] tracking-wider text-muted-foreground uppercase">
                <th scope="col" className="px-4 py-2 font-semibold">Quando</th>
                <th scope="col" className="px-4 py-2 font-semibold">Para</th>
                <th scope="col" className="px-4 py-2 font-semibold">Assunto</th>
                <th scope="col" className="px-4 py-2 font-semibold">Situação</th>
              </tr>
            </thead>
            <tbody>
              {dados === null && !erro &&
                Array.from({ length: 5 }, (_, i) => (
                  <tr key={i}>
                    {[24, 36, 64, 18].map((w, j) => (
                      <td key={j} className="px-4 py-3"><Skeleton className="h-3.5" style={{ width: `${w * 4}px` }} /></td>
                    ))}
                  </tr>
                ))}
              {visiveis.map((e) => (
                <tr
                  key={e.id}
                  tabIndex={0}
                  onClick={() => setAberto(e)}
                  onKeyDown={(ev) => ev.key === "Enter" && setAberto(e)}
                  className="cursor-pointer border-t border-border/70 transition-colors outline-none hover:bg-secondary/50 focus-visible:bg-secondary/60"
                >
                  <td className="px-4 py-3 whitespace-nowrap text-muted-foreground tabular-nums">{formatoData.format(new Date(e.em))}</td>
                  <td className="max-w-56 truncate px-4 py-3 font-medium">{destinos(e)}</td>
                  <td className="px-4 py-3">{e.assunto}</td>
                  <td className="px-4 py-3"><Selo situacao={e.situacao} /></td>
                </tr>
              ))}
              {dados !== null && visiveis.length === 0 && (
                <tr><td colSpan={4} className="px-4 py-10 text-center text-muted-foreground">Nenhum e-mail.</td></tr>
              )}
            </tbody>
          </table>
        </div>
      </Card>

      <Dialog open={aberto !== null} onOpenChange={(v) => !v && setAberto(null)}>
        {aberto && (
          <SheetContent titulo={aberto.assunto} className="max-w-lg">
            <div className="flex flex-wrap items-center gap-2 text-xs text-muted-foreground">
              <Selo situacao={aberto.situacao} />
              <span className="tabular-nums">{formatoData.format(new Date(aberto.em))}</span>
            </div>
            {aberto.erro && <p className="rounded-lg bg-red-50 px-3 py-2 font-mono text-xs text-red-700 ring-1 ring-red-200">{aberto.erro}</p>}
            <div className="flex flex-col gap-1.5">
              <span className="text-[11px] font-semibold tracking-wider text-muted-foreground uppercase">Para</span>
              <ul className="flex flex-col gap-1">
                {aberto.para.map((d) => (
                  <li key={`${d.nome}-${d.email}`} className="flex items-baseline justify-between gap-3 rounded-lg px-2 py-1 text-sm transition-colors hover:bg-muted">
                    <span className="font-medium">{d.nome}</span>
                    <span className={cn("truncate text-xs", d.email ? "text-muted-foreground" : "text-amber-700")}>{d.email ?? "sem e-mail cadastrado"}</span>
                  </li>
                ))}
              </ul>
              {aberto.desviado_para && <span className="text-xs text-muted-foreground">Desviado para {aberto.desviado_para}</span>}
            </div>
            <div className="rounded-xl border border-border bg-muted/40 p-4 text-sm leading-relaxed whitespace-pre-line">{aberto.texto}</div>
            {aberto.link && (
              <Link
                to={aberto.link.startsWith("/admin") ? aberto.link : `/admin/protocolos/${encodeURIComponent(aberto.protocolo ?? "")}`}
                onClick={() => setAberto(null)}
                className="inline-flex w-fit items-center gap-2 rounded-lg px-3 py-2 text-sm font-semibold text-primary transition-colors hover:bg-primary/10"
              >
                <ExternalLink className="size-4" /> {aberto.link.startsWith("/admin") ? "Abrir no Construtor" : `Abrir o protocolo #${aberto.protocolo}`}
              </Link>
            )}
          </SheetContent>
        )}
      </Dialog>
    </div>
  );
}
