import { useEffect, useRef, useState, type FormEvent, type KeyboardEvent } from "react";
import { Link, useNavigate } from "react-router-dom";
import { motion } from "motion/react";
import { ArrowRight, ArrowUpRight, CornerDownLeft, Search, SearchX } from "lucide-react";
import { api, type ProcessoResumo, type Usuario } from "../api";
import { Skeleton } from "@/components/ui/basicos";
import { Button } from "@/components/ui/button";
import { cn } from "@/lib/utils";
import { SelosVersao, SeloSigla, Vazio } from "./visual";

function primeiroNome(nome: string) {
  return nome.split(" ")[0];
}

export default function Processos({ usuario }: { usuario: Usuario }) {
  const navigate = useNavigate();
  const [termo, setTermo] = useState("");
  const [buscado, setBuscado] = useState("");
  const [processos, setProcessos] = useState<ProcessoResumo[] | null>(null);
  const [sugestoes, setSugestoes] = useState<ProcessoResumo[]>([]);
  const [aberta, setAberta] = useState(false);
  const [destaque, setDestaque] = useState(0);
  const [erro, setErro] = useState<string | null>(null);
  const caixa = useRef<HTMLDivElement>(null);

  useEffect(() => {
    api
      .processos(buscado)
      .then(setProcessos)
      .catch(() => setErro("Não foi possível carregar os processos."));
  }, [buscado]);

  // a lista da barra de busca acompanha o que se digita (com uma pequena espera)
  useEffect(() => {
    const t = setTimeout(() => {
      api.processos(termo.trim()).then((l) => { setSugestoes(l); setDestaque(0); }).catch(() => setSugestoes([]));
    }, 150);
    return () => clearTimeout(t);
  }, [termo]);

  // a busca não começa ativa: se o navegador puser o foco nela ao abrir a tela, tira
  useEffect(() => {
    const ativo = document.activeElement;
    if (ativo instanceof HTMLElement && ativo.id === "busca") ativo.blur();
  }, []);

  // fecha a lista ao clicar fora
  useEffect(() => {
    const fora = (e: MouseEvent) => {
      if (caixa.current && !caixa.current.contains(e.target as Node)) setAberta(false);
    };
    document.addEventListener("mousedown", fora);
    return () => document.removeEventListener("mousedown", fora);
  }, []);

  const abrir = (p: ProcessoResumo) => navigate(`/processos/${encodeURIComponent(p.codigo)}`);

  const buscar = (e: FormEvent) => {
    e.preventDefault();
    if (aberta && sugestoes[destaque]) {
      abrir(sugestoes[destaque]);
      return;
    }
    setBuscado(termo.trim());
  };

  const teclas = (e: KeyboardEvent<HTMLInputElement>) => {
    if (e.key === "ArrowDown") {
      e.preventDefault();
      setAberta(true);
      setDestaque((d) => Math.min(d + 1, sugestoes.length - 1));
    } else if (e.key === "ArrowUp") {
      e.preventDefault();
      setDestaque((d) => Math.max(d - 1, 0));
    } else if (e.key === "Escape") {
      setAberta(false);
    }
  };

  const areas = [...new Set((processos ?? []).map((p) => p.area))];

  return (
    <div className="flex flex-col gap-8">
      <section className="relative z-10 flex flex-col gap-5 rounded-2xl border border-border bg-gradient-to-br from-indigo-50/80 via-card to-card p-6 shadow-xs md:p-8">
        <div className="flex flex-col gap-1">
          <p className="text-sm font-medium text-primary">Olá, {primeiroNome(usuario.nome)}.</p>
          <h1 className="text-3xl font-semibold tracking-tight md:text-4xl">Escolha o processo desejado</h1>
        </div>
        <form className="flex flex-col gap-2" onSubmit={buscar} role="search">
          <label htmlFor="busca" className="text-sm text-muted-foreground">
            Descreva com suas palavras ou digite o código do processo.
          </label>
          <div className="flex flex-wrap gap-2">
            <div ref={caixa} className="relative min-w-60 flex-1">
              <Search aria-hidden="true" className="pointer-events-none absolute top-1/2 left-4 size-5 -translate-y-1/2 text-muted-foreground" />
              <input
                id="busca"
                type="search"
                role="combobox"
                aria-expanded={aberta}
                aria-controls="lista-processos"
                aria-autocomplete="list"
                autoComplete="off"
                value={termo}
                onClick={() => setAberta(true)}
                onKeyDown={teclas}
                onChange={(e) => {
                  setTermo(e.target.value);
                  setAberta(true);
                  if (!e.target.value) setBuscado("");
                }}
                placeholder="Ex.: liberar acesso para funcionária nova"
                className="h-12 w-full rounded-xl border border-border bg-card pr-4 pl-12 text-[15px] shadow-xs transition-colors outline-none placeholder:text-muted-foreground hover:border-zinc-300 focus:border-primary focus:ring-4 focus:ring-primary/15"
              />
              {aberta && (
                <ul id="lista-processos" role="listbox"
                  className="absolute inset-x-0 top-[calc(100%+6px)] z-30 flex max-h-80 flex-col gap-0.5 overflow-y-auto rounded-xl border border-border bg-card p-1.5 shadow-[0_16px_40px_-16px_rgba(0,0,0,0.3)]">
                  {sugestoes.length === 0 ? (
                    <li className="px-3 py-2.5 text-sm text-muted-foreground">Nenhum processo encontrado.</li>
                  ) : (
                    sugestoes.map((p, i) => (
                      <li key={p.codigo} role="option" aria-selected={i === destaque}
                        className={cn("flex cursor-pointer items-center gap-3 rounded-lg px-3 py-2", i === destaque && "bg-primary/[0.07]")}
                        onMouseEnter={() => setDestaque(i)}
                        onMouseDown={(e) => { e.preventDefault(); abrir(p); }}>
                        <SeloSigla>{p.codigo}</SeloSigla>
                        <SelosVersao producao={p.producao} homologacao={p.homologacao} />
                        <span className="min-w-0 flex-1">
                          <strong className="block truncate text-sm font-medium">{p.nome}</strong>
                          <span className="block truncate text-xs text-muted-foreground">{p.area}{p.descricao ? ` · ${p.descricao}` : ""}</span>
                        </span>
                        {i === destaque && <CornerDownLeft className="size-4 shrink-0 text-muted-foreground" />}
                      </li>
                    ))
                  )}
                </ul>
              )}
            </div>
            <Button type="submit" size="lg" className="rounded-xl">Buscar</Button>
          </div>
        </form>
      </section>

      {erro && <p className="rounded-lg border border-destructive/30 bg-destructive/5 px-4 py-3 text-sm text-destructive">{erro}</p>}

      {processos === null && !erro && (
        <div className="grid gap-4 sm:grid-cols-2 lg:grid-cols-3">
          {[0, 1, 2].map((i) => <Skeleton key={i} className="h-40 rounded-xl" />)}
        </div>
      )}

      {processos && processos.length === 0 && (
        <Vazio icone={SearchX} titulo={`Nenhum processo encontrado para “${buscado}”.`}>Tente outras palavras.</Vazio>
      )}

      {areas.map((area) => (
        <section key={area} className="flex flex-col gap-3" aria-labelledby={`area-${area}`}>
          <h2 id={`area-${area}`} className="text-xs font-semibold tracking-wider text-muted-foreground uppercase">{area}</h2>
          <div className="grid gap-4 sm:grid-cols-2 lg:grid-cols-3">
            {processos!
              .filter((p) => p.area === area)
              .map((p, i) => (
                <motion.div key={p.codigo} initial={{ opacity: 0, y: 6 }} animate={{ opacity: 1, y: 0, transition: { delay: Math.min(i * 0.04, 0.3) } }}>
                  <Link to={`/processos/${encodeURIComponent(p.codigo)}`}
                    className="group flex h-full flex-col gap-3 rounded-xl border border-border bg-card p-5 shadow-xs transition-all duration-200 hover:-translate-y-0.5 hover:border-primary/40 hover:shadow-[0_12px_28px_-16px_rgba(79,70,229,0.45)]">
                    <div className="flex items-center justify-between gap-2">
                      <span className="flex flex-wrap items-center gap-2">
                        <SeloSigla>{p.codigo}</SeloSigla>
                        <SelosVersao producao={p.producao} homologacao={p.homologacao} />
                      </span>
                      <span className="flex size-8 items-center justify-center rounded-lg bg-muted text-muted-foreground transition-colors group-hover:bg-primary group-hover:text-white">
                        <ArrowUpRight className="size-4" />
                      </span>
                    </div>
                    <div className="flex flex-1 flex-col gap-1">
                      <strong className="text-lg leading-snug font-semibold">{p.nome}</strong>
                      {p.descricao && <span className="line-clamp-2 text-sm text-muted-foreground">{p.descricao}</span>}
                    </div>
                    <span className="inline-flex items-center gap-1 text-sm font-medium text-primary opacity-80 transition-opacity group-hover:opacity-100">
                      Abrir solicitação <ArrowRight className="size-4 transition-transform group-hover:translate-x-0.5" />
                    </span>
                  </Link>
                </motion.div>
              ))}
          </div>
        </section>
      ))}
    </div>
  );
}
