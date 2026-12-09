/* Aba Publicar: rascunho → homologação → produção.
   Publicar em homologação deixa a versão só para os admins testarem no Workspace. Depois de
   pelo menos 1 protocolo de teste, o botão vira "Publicar em produção", que pede 2 verificações:
   quem pede já conta como a 1ª e falta mais 1 admin aprovar. Aprovar ou recusar manda e-mail
   (no protótipo, simulado: fica guardado e aparece aqui). */
import { useState } from "react";
import { useNavigate } from "react-router-dom";
import {
  Check, CircleCheck, CircleX, CloudUpload, Code, FlaskConical, Hourglass, Mail, Rocket, RotateCcw, ShieldCheck, Undo2, X,
  type LucideIcon,
} from "lucide-react";
import { api, type EnvioProducao, type PublicacaoProcesso } from "@/api";
import { toast } from "@/components/ui/avisos";
import { Card, Label, Textarea } from "@/components/ui/basicos";
import { Button } from "@/components/ui/button";
import { Dialog, DialogContent } from "@/components/ui/sobreposicoes";
import { cn } from "@/lib/utils";

const data = new Intl.DateTimeFormat("pt-BR", { dateStyle: "short", timeStyle: "short" });
const quando = (iso: string | null) => (iso ? data.format(new Date(iso)) : "");

type Props = {
  codigo: string;
  pub: PublicacaoProcesso | null;
  aoMudar: (p: PublicacaoProcesso) => void;
  temRascunho: boolean;
  rotuloRascunho: string;
  rotuloNoAr: string | null;
  /** A verificação acusa algo (ou ainda está salvando): não publica. */
  bloqueado: boolean;
  /** Modo produção: aqui só se aprova ou recusa. */
  producao: boolean;
  /** Salva o rascunho e publica em homologação (o editor recarrega tudo depois). */
  aoPublicarHomologacao: () => Promise<void>;
  aoDescartar?: () => void;
};

/** feito: a versão em andamento já passou por aqui (✓). atual: está aqui agora.
    noar: produção com uma versão no ar (sem ✓: não quer dizer que passou pela homologação). */
type EstadoEtapa = "feito" | "atual" | "pendente" | "noar";

function Etapa({ icone: Icone, titulo, valor, detalhes, estado, ultima }: {
  icone: LucideIcon; titulo: string; valor: string; detalhes?: string[]; estado: EstadoEtapa; ultima?: boolean;
}) {
  return (
    <li className="group relative flex min-w-0 flex-1 gap-3 md:flex-col md:gap-3">
      {/* linha até a próxima etapa */}
      {!ultima && (
        <span aria-hidden="true" className={cn(
          "absolute top-10 bottom-[-0.75rem] left-[1.125rem] w-0.5 rounded-full md:top-[1.0625rem] md:right-[-1.25rem] md:bottom-auto md:left-[2.75rem] md:h-0.5 md:w-auto",
          estado === "feito" ? "bg-emerald-300" : "bg-border")} />
      )}
      <span className={cn(
        "relative z-10 flex size-9 shrink-0 items-center justify-center rounded-full ring-1 transition-all duration-200 group-hover:scale-105",
        (estado === "feito" || estado === "noar") && "bg-emerald-50 text-emerald-600 ring-emerald-200",
        estado === "atual" && "bg-primary text-primary-foreground shadow-md shadow-primary/25 ring-primary",
        estado === "pendente" && "bg-white text-muted-foreground ring-border")}>
        {estado === "feito" ? <Check className="size-4" /> : <Icone className="size-4" />}
        {estado === "atual" && <span className="absolute inset-0 animate-ping rounded-full bg-primary/30 [animation-duration:2s]" />}
      </span>
      <div className={cn(
        "flex min-w-0 flex-1 flex-col gap-0.5 rounded-xl border px-3.5 py-3 transition-all duration-200 group-hover:-translate-y-0.5 group-hover:shadow-sm",
        estado === "atual" ? "border-primary/30 bg-primary/[0.04]" : "border-border bg-white")}>
        <span className={cn("text-[11px] font-semibold tracking-wider uppercase",
          estado === "atual" ? "text-primary" : estado === "pendente" ? "text-muted-foreground" : "text-emerald-700")}>{titulo}</span>
        <span className={cn("text-sm font-semibold break-words", estado === "pendente" && "text-muted-foreground")}>{valor}</span>
        {detalhes?.map((d) => <span key={d} className="text-xs break-words text-muted-foreground">{d}</span>)}
      </div>
    </li>
  );
}

const STATUS: Record<EnvioProducao["status"], { texto: string; classe: string }> = {
  aguardando: { texto: "Aguardando 2º admin", classe: "bg-amber-50 text-amber-800 ring-amber-200" },
  aprovado: { texto: "Publicado em produção", classe: "bg-emerald-50 text-emerald-700 ring-emerald-200" },
  recusado: { texto: "Recusado", classe: "bg-red-50 text-red-700 ring-red-200" },
  cancelado: { texto: "Cancelado", classe: "bg-zinc-100 text-zinc-600 ring-zinc-200" },
};

export function PublicarAmbientes(props: Props) {
  const { codigo, pub, aoMudar, temRascunho, rotuloRascunho, rotuloNoAr, bloqueado, producao } = props;
  const navegar = useNavigate();
  const [confirmar, setConfirmar] = useState<"homologacao" | "producao" | "recusar" | null>(null);
  const [motivo, setMotivo] = useState("");
  const [ocupado, setOcupado] = useState(false);

  if (!pub) return null;
  const nome = (login: string | null) => (login ? pub.nomes[login] ?? login : "");
  const emHomologacao = pub.homologacao !== null;
  const envio = pub.envio;
  const meu = envio?.pedido_por === pub.voce;
  // o botão principal: com alterações novas publica em homologação; senão, em produção
  const fase: "homologacao" | "producao" | "aguardando" | "nada" =
    envio ? "aguardando" : temRascunho ? "homologacao" : emHomologacao ? "producao" : "nada";

  // onde está a versão em andamento: o ✓ só aparece nas etapas por onde ela já passou
  const etapaAtual: "dev" | "hml" | "prod" | "nada" =
    envio ? "prod" : temRascunho ? "dev" : emHomologacao ? "hml" : "nada";

  const agir = async (f: () => Promise<PublicacaoProcesso | void>, ok: string) => {
    setOcupado(true);
    try {
      const r = await f();
      if (r) aoMudar(r);
      toast.success(ok);
      setConfirmar(null);
      setMotivo("");
    } catch (e) {
      toast.error((e as Error).message);
    } finally {
      setOcupado(false);
    }
  };

  return (
    <>
      <Card className="gap-5">
        <h2 className="text-base font-semibold">Situação</h2>
        <ol className="flex flex-col gap-3 md:flex-row md:gap-6">
          <Etapa icone={Code} titulo="Desenvolvimento"
            valor={temRascunho ? `Rascunho da v${rotuloRascunho}` : "Sem alterações novas"}
            estado={etapaAtual === "dev" ? "atual" : etapaAtual === "nada" ? "pendente" : "feito"} />
          <Etapa icone={FlaskConical} titulo="Homologação"
            valor={emHomologacao ? `v${pub.rotulo_homologacao} em teste` : "Nada em teste"}
            detalhes={emHomologacao ? [
              `${pub.testes} protocolo${pub.testes === 1 ? "" : "s"} de teste`,
              `${nome(pub.homologado_por)} · ${quando(pub.homologado_em)}`,
            ] : undefined}
            estado={etapaAtual === "hml" ? "atual" : etapaAtual === "prod" ? "feito" : "pendente"} />
          <Etapa icone={Rocket} titulo="Produção" ultima
            valor={rotuloNoAr ? `No ar: v${rotuloNoAr}` : "Ainda não publicado"}
            detalhes={envio ? [`v${envio.rotulo} aguardando o 2º admin`] : undefined}
            estado={etapaAtual === "prod" ? "atual" : rotuloNoAr ? "noar" : "pendente"} />
        </ol>

        {temRascunho && emHomologacao && !envio && (
          <p className="text-sm text-muted-foreground">
            Há alterações depois da v{pub.rotulo_homologacao} que está em homologação: publique em homologação de novo para testá-las.
          </p>
        )}

        {/* ação principal */}
        {fase === "homologacao" && !producao && (
          <div className="flex flex-wrap gap-2 border-t border-border/70 pt-4">
            <Button type="button" size="lg" disabled={bloqueado} onClick={() => setConfirmar("homologacao")}>
              {bloqueado ? <CloudUpload /> : <FlaskConical />} Publicar em homologação
            </Button>
            {props.aoDescartar && (
              <Button type="button" variant="outline" size="lg" onClick={props.aoDescartar}><RotateCcw /> Descartar alterações</Button>
            )}
          </div>
        )}

        {fase === "producao" && !producao && (
          <div className="flex flex-col gap-3 border-t border-border/70 pt-4">
            {pub.testes === 0 && (
              <p role="status" className="flex items-start gap-2 rounded-lg border border-amber-200 bg-amber-50 px-3 py-2.5 text-sm text-amber-900">
                <ShieldCheck className="mt-0.5 size-4 shrink-0 text-amber-600" />
                <span><strong>Regra:</strong> pelo menos 1 protocolo precisa ser criado e testado na homologação antes de publicar em produção. Abra o processo em Workspace › Processos (aparece com o selo “Em homologação”) e envie um pedido de teste.</span>
              </p>
            )}
            <div className="flex flex-wrap gap-2">
              <Button type="button" size="lg" disabled={pub.testes === 0 || bloqueado} onClick={() => setConfirmar("producao")}>
                <Rocket /> Publicar em produção
              </Button>
              <Button type="button" variant="outline" size="lg" onClick={() => navegar(`/processos/${encodeURIComponent(codigo)}`)}>
                <FlaskConical /> Testar no Workspace
              </Button>
            </div>
          </div>
        )}

        {envio && (
          <div className="flex flex-col gap-3 rounded-xl border border-amber-200 bg-amber-50/60 p-4">
            <div className="flex flex-wrap items-center gap-2">
              <Hourglass className="size-4 text-amber-600" />
              <strong className="text-sm">Publicar a v{envio.rotulo} em produção · aguardando aprovação</strong>
            </div>
            <ul className="flex flex-col gap-1 text-sm">
              <li className="flex items-center gap-2"><CircleCheck className="size-4 text-emerald-600" /> 1ª verificação: {nome(envio.pedido_por)} pediu em {quando(envio.pedido_em)}</li>
              <li className="flex items-center gap-2 text-muted-foreground"><span className="flex size-4 items-center justify-center"><span className="size-1.5 rounded-full bg-current" /></span> 2ª verificação: falta 1 admin aprovar{meu ? " (outro admin, não você)" : ""}</li>
            </ul>
            <Mudancas itens={envio.mudancas} />
            <div className="flex flex-wrap gap-2">
              {meu ? (
                <Button type="button" variant="outline" disabled={ocupado}
                  onClick={() => void agir(() => api.cancelarProducao(codigo), "Pedido de produção cancelado.")}>
                  <Undo2 /> Cancelar pedido
                </Button>
              ) : (
                <>
                  <Button type="button" disabled={ocupado}
                    onClick={() => void agir(() => api.aprovarProducao(codigo), `v${envio.rotulo} publicada em produção. O e-mail de confirmação foi enviado.`)}>
                    <ShieldCheck /> Aprovar e publicar em produção
                  </Button>
                  <Button type="button" variant="outline" disabled={ocupado} onClick={() => setConfirmar("recusar")}
                    className="border-destructive/30 text-destructive hover:bg-destructive/5 hover:text-destructive">
                    <X /> Recusar
                  </Button>
                </>
              )}
            </div>
          </div>
        )}
      </Card>

      {pub.envios.some((e) => e.status !== "aguardando") && (
        <Card className="gap-3">
          <h2 className="text-base font-semibold">Envios para produção</h2>
          <ul className="flex flex-col gap-2">
            {pub.envios.filter((e) => e.status !== "aguardando").map((e, i) => (
              <li key={i} className="flex flex-col gap-2 rounded-lg border border-border px-3 py-2.5 text-sm transition-colors hover:bg-muted/40">
                <div className="flex flex-wrap items-center gap-2">
                  <strong>v{e.rotulo}</strong>
                  <span className={cn("rounded-full px-2 py-0.5 text-xs font-medium ring-1", STATUS[e.status].classe)}>{STATUS[e.status].texto}</span>
                  <span className="text-xs text-muted-foreground">
                    pedido por {nome(e.pedido_por)} em {quando(e.pedido_em)}
                    {e.decidido_por && ` · ${e.status === "aprovado" ? "aprovado" : e.status === "recusado" ? "recusado" : "cancelado"} por ${nome(e.decidido_por)} em ${quando(e.decidido_em)}`}
                  </span>
                </div>
                {e.motivo && <p className="m-0 text-xs text-muted-foreground">Motivo: {e.motivo}</p>}
                {e.emails.length > 0 && (
                  <details className="group text-xs">
                    <summary className="inline-flex cursor-pointer items-center gap-1.5 text-muted-foreground hover:text-foreground">
                      <Mail className="size-3.5" /> E-mails enviados ({e.emails.length})
                    </summary>
                    <ul className="mt-2 flex flex-col gap-2">
                      {e.emails.map((m, j) => (
                        <li key={j} className="rounded-md bg-muted/60 px-3 py-2">
                          <p className="m-0 font-medium">{m.assunto}</p>
                          <p className="m-0 text-muted-foreground">Para: {m.para.join(", ")} · {quando(m.em)}</p>
                          <p className="m-0 mt-1 whitespace-pre-line">{m.texto}</p>
                        </li>
                      ))}
                    </ul>
                    <p className="mt-1 text-muted-foreground">No protótipo o e-mail não sai: fica guardado aqui.</p>
                  </details>
                )}
              </li>
            ))}
          </ul>
        </Card>
      )}

      {/* publicar em homologação */}
      <Dialog open={confirmar === "homologacao"} onOpenChange={(v) => !v && setConfirmar(null)}>
        <DialogContent titulo={`Publicar a v${rotuloRascunho} em homologação?`} className="max-w-md">
          <p className="text-sm text-muted-foreground">
            Só os admins veem esta versão, em Workspace › Processos, para testar. Depois de pelo menos 1 protocolo de teste, ela pode ir para produção com a aprovação de 2 admins.
            {emHomologacao && ` A v${pub.rotulo_homologacao} que está em homologação é trocada.`}
          </p>
          <div className="flex justify-end gap-2 pt-4">
            <Button variant="ghost" onClick={() => setConfirmar(null)}>Cancelar</Button>
            <Button disabled={ocupado}
              onClick={() => void agir(props.aoPublicarHomologacao, `Publicado na homologação. Teste o processo em Workspace › Processos.`)}>
              <FlaskConical /> Publicar em homologação
            </Button>
          </div>
        </DialogContent>
      </Dialog>

      {/* pedir produção: mostra as mudanças */}
      <Dialog open={confirmar === "producao"} onOpenChange={(v) => !v && setConfirmar(null)}>
        <DialogContent titulo={`Publicar a v${pub.rotulo_homologacao} em produção?`} className="max-w-lg">
          <div className="flex flex-col gap-3 text-sm">
            <Mudancas itens={pub.mudancas} />
            <p className="m-0 text-muted-foreground">
              São 2 verificações: este pedido conta como a sua, e falta mais 1 admin aprovar. Ao aprovar ou recusar, um e-mail é enviado para os admins.
            </p>
          </div>
          <div className="flex justify-end gap-2 pt-4">
            <Button variant="ghost" onClick={() => setConfirmar(null)}>Cancelar</Button>
            <Button disabled={ocupado}
              onClick={() => void agir(() => api.pedirProducao(codigo), "Pedido enviado. Falta 1 admin aprovar.")}>
              <Rocket /> Pedir publicação em produção
            </Button>
          </div>
        </DialogContent>
      </Dialog>

      {/* recusar */}
      <Dialog open={confirmar === "recusar"} onOpenChange={(v) => !v && setConfirmar(null)}>
        <DialogContent titulo={`Recusar a v${envio?.rotulo ?? ""} em produção?`} className="max-w-md">
          <div className="flex flex-col gap-1.5">
            <Label htmlFor="motivo-recusa">Motivo (vai no e-mail para quem pediu)</Label>
            <Textarea id="motivo-recusa" rows={3} value={motivo} onChange={(e) => setMotivo(e.target.value)} />
          </div>
          <div className="flex justify-end gap-2 pt-4">
            <Button variant="ghost" onClick={() => setConfirmar(null)}>Cancelar</Button>
            <Button variant="destructive" disabled={ocupado || motivo.trim().length < 3}
              onClick={() => void agir(() => api.recusarProducao(codigo, motivo.trim()), "Envio recusado. Quem pediu foi avisado por e-mail.")}>
              <CircleX /> Recusar
            </Button>
          </div>
        </DialogContent>
      </Dialog>
    </>
  );
}

function Mudancas({ itens }: { itens: string[] }) {
  return (
    <div className="flex flex-col gap-1.5">
      <span className="text-xs font-semibold tracking-wide text-muted-foreground uppercase">Mudanças feitas no desenvolvimento</span>
      <ul className="flex max-h-56 flex-col gap-1 overflow-y-auto rounded-lg border border-border bg-white p-2 text-sm">
        {itens.map((m, i) => (
          <li key={i} className="flex items-start gap-2 rounded px-1.5 py-1 hover:bg-muted/50">
            <span className="mt-2 size-1.5 shrink-0 rounded-full bg-primary/60" /> {m}
          </li>
        ))}
      </ul>
    </div>
  );
}
