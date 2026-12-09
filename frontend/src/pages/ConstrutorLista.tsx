import { motion } from "motion/react";
import { ChevronRight, CircleAlert, MonitorCheck, Plus, Workflow } from "lucide-react";
import { useEffect, useState, type FormEvent } from "react";
import { Link, useNavigate } from "react-router-dom";
import { api, type ProcessoNoConstrutor } from "../api";
import { Card, Input, Label, Skeleton } from "@/components/ui/basicos";
import { Button } from "@/components/ui/button";
import { CampoArea } from "../construtor/CampoArea";
import { useAmbiente } from "@/components/FaixaAmbiente";
import { quando } from "./formatos";
import { CabecalhoPagina, SeloSigla, Vazio } from "./visual";

export default function ConstrutorLista() {
  const [processos, setProcessos] = useState<ProcessoNoConstrutor[] | null>(null);
  const [novo, setNovo] = useState({ codigo: "", nome: "", area: "" });
  const [erro, setErro] = useState<string | null>(null);
  const navigate = useNavigate();
  const producao = useAmbiente()?.ambiente === "prod";

  useEffect(() => {
    api.construtorProcessos().then(setProcessos).catch((e: Error) => setErro(e.message));
  }, []);

  const criar = async (e: FormEvent) => {
    e.preventDefault();
    setErro(null);
    try {
      const r = await api.criarProcesso(novo.codigo.trim().toUpperCase(), novo.nome.trim(), novo.area.trim());
      navigate(`/admin/construtor/${encodeURIComponent(r.processo.codigo)}`);
    } catch (err) {
      setErro((err as Error).message);
    }
  };

  return (
    <div className="flex flex-col gap-6">
      <CabecalhoPagina titulo="Construtor de processos" />

      {producao ? (
        <p className="flex items-center gap-2 rounded-xl border border-indigo-200 bg-indigo-50 px-4 py-3 text-sm text-indigo-900">
          <MonitorCheck className="size-4 shrink-0" /> Produção: processos novos e alterações chegam da homologação, com a aprovação de 2 admins.
        </p>
      ) : (
      <Card className="gap-4">
        <h2 className="text-base font-semibold">Novo processo</h2>
        <form className="flex flex-wrap items-end gap-3" onSubmit={criar}>
          <div className="flex w-36 flex-col gap-1.5">
            <Label htmlFor="novo-codigo">Código</Label>
            <Input id="novo-codigo" required placeholder="RH.01" pattern="[A-Za-z]{2,5}\.\d{2}" title="Ex.: RH.01"
              className="font-mono uppercase placeholder:normal-case"
              value={novo.codigo} onChange={(e) => setNovo({ ...novo, codigo: e.target.value })} />
          </div>
          <div className="flex min-w-[220px] flex-1 flex-col gap-1.5">
            <Label htmlFor="novo-nome">Nome</Label>
            <Input id="novo-nome" required minLength={3} placeholder="Pedido de uniforme" value={novo.nome}
              onChange={(e) => setNovo({ ...novo, nome: e.target.value })} />
          </div>
          <div className="flex w-44 flex-col gap-1.5">
            <Label htmlFor="novo-area">Área</Label>
            <CampoArea id="novo-area" required placeholder="RH" valor={novo.area} areas={(processos ?? []).map((p) => p.area)}
              aoMudar={(area) => setNovo({ ...novo, area })} />
          </div>
          <Button type="submit"><Plus /> Criar</Button>
        </form>
        {erro && (
          <p role="alert" className="flex items-start gap-2 rounded-lg border border-destructive/30 bg-destructive/5 px-3 py-2.5 text-sm text-destructive">
            <CircleAlert className="mt-0.5 size-4 shrink-0" /> {erro}
          </p>
        )}
      </Card>
      )}

      {processos === null && !erro && (
        <div className="flex flex-col gap-2">{[0, 1, 2].map((i) => <Skeleton key={i} className="h-16 rounded-xl" />)}</div>
      )}

      {processos && processos.length === 0 && (
        <Vazio icone={Workflow} titulo="Nenhum processo ainda." />
      )}

      {processos && processos.length > 0 && (
        <div className="overflow-hidden rounded-xl border border-border bg-card shadow-xs">
          <div className="hidden grid-cols-[minmax(0,1.6fr)_minmax(0,1fr)_minmax(0,1fr)_16px] gap-4 border-b border-border bg-muted/40 px-5 py-2.5 text-xs font-semibold text-muted-foreground md:grid">
            <span>Processo</span><span>Versão no ar</span><span>Situação</span><span />
          </div>
          <ul>
            {processos.map((p, i) => (
              <motion.li key={p.codigo} initial={{ opacity: 0 }} animate={{ opacity: 1, transition: { delay: Math.min(i * 0.03, 0.2) } }}
                className="border-b border-border/70 last:border-b-0">
                <Link to={`/admin/construtor/${encodeURIComponent(p.codigo)}`}
                  className="group grid grid-cols-1 gap-2 px-5 py-3.5 text-foreground no-underline transition-colors hover:bg-primary/[0.03] hover:text-foreground md:grid-cols-[minmax(0,1.6fr)_minmax(0,1fr)_minmax(0,1fr)_16px] md:items-center md:gap-4">
                  <span className="flex min-w-0 items-center gap-3">
                    <span className="w-[72px] shrink-0"><SeloSigla>{p.codigo}</SeloSigla></span>
                    <span className="flex min-w-0 flex-col">
                      <span className="truncate text-sm font-medium transition-colors group-hover:text-primary">{p.nome}</span>
                      <span className="text-xs text-muted-foreground">{p.area}</span>
                    </span>
                  </span>
                  <span className="flex flex-col text-sm">
                    {p.versao_publicada ? <span className="font-medium tabular-nums">v{p.rotulo_publicada ?? p.versao_publicada}</span> : <span className="text-muted-foreground">Não publicado</span>}
                    {p.publicado_em && <span className="text-xs text-muted-foreground">por {p.publicado_por} em {quando(p.publicado_em)}</span>}
                  </span>
                  <span className="flex flex-wrap gap-1.5">
                    {p.aguardando_aprovacao ? (
                      <span className="inline-flex items-center gap-1.5 rounded-full bg-indigo-50 px-2.5 py-1 text-xs font-medium text-indigo-800 ring-1 ring-indigo-200">
                        <span className="size-1.5 rounded-full bg-current opacity-70" /> Aguardando aprovação · v{p.rotulo_homologacao}
                      </span>
                    ) : p.rotulo_homologacao && (
                      <span className="inline-flex items-center gap-1.5 rounded-full bg-amber-50 px-2.5 py-1 text-xs font-medium text-amber-800 ring-1 ring-amber-200">
                        <span className="size-1.5 rounded-full bg-current opacity-70" /> Publicado na homologação · v{p.rotulo_homologacao}
                      </span>
                    )}
                    {p.tem_rascunho ? (
                      <span className="inline-flex items-center gap-1.5 rounded-full bg-amber-50 px-2.5 py-1 text-xs font-medium text-amber-800 ring-1 ring-amber-200">
                        <span className="size-1.5 rounded-full bg-current opacity-70" /> Alterações não publicadas
                      </span>
                    ) : !p.rotulo_homologacao && (
                      <span className="inline-flex items-center gap-1.5 rounded-full bg-emerald-50 px-2.5 py-1 text-xs font-medium text-emerald-700 ring-1 ring-emerald-200">
                        <span className="size-1.5 rounded-full bg-current opacity-70" /> Publicado
                      </span>
                    )}
                  </span>
                  <ChevronRight className="hidden size-4 text-muted-foreground transition-transform group-hover:translate-x-0.5 md:block" />
                </Link>
              </motion.li>
            ))}
          </ul>
        </div>
      )}
    </div>
  );
}
