import { LogIn, LogOut, Search, ShieldX } from "lucide-react";
import { useEffect, useMemo, useState } from "react";
import { api, type AcessoLog } from "@/api";
import { Card, Input, Skeleton } from "@/components/ui/basicos";
import { Segmentado } from "@/components/ui/escolhas";
import { cn } from "@/lib/utils";

const formatoData = new Intl.DateTimeFormat("pt-BR", { dateStyle: "short", timeStyle: "medium" });

const RESULTADO: Record<AcessoLog["resultado"], { rotulo: string; icone: typeof LogIn; cor: string }> = {
  entrou: { rotulo: "Entrou", icone: LogIn, cor: "bg-emerald-50 text-emerald-700 ring-emerald-200" },
  saiu: { rotulo: "Saiu", icone: LogOut, cor: "bg-zinc-100 text-zinc-700 ring-zinc-200" },
  barrado: { rotulo: "Barrado", icone: ShieldX, cor: "bg-red-50 text-red-700 ring-red-200" },
};

type Filtro = "todos" | AcessoLog["resultado"];

/** Administração › Log de acessos: quem entrou, saiu ou foi barrado, e quando. */
export default function LogAcessos() {
  const [acessos, setAcessos] = useState<AcessoLog[] | null>(null);
  const [erro, setErro] = useState<string | null>(null);
  const [busca, setBusca] = useState("");
  const [filtro, setFiltro] = useState<Filtro>("todos");

  useEffect(() => {
    api.logAcessos().then(setAcessos).catch((e: Error) => setErro(e.message));
  }, []);

  const contagem = (f: Filtro) => (acessos ?? []).filter((a) => f === "todos" || a.resultado === f).length;
  const visiveis = useMemo(() => {
    const termo = busca.trim().toLowerCase();
    return (acessos ?? []).filter(
      (a) => (filtro === "todos" || a.resultado === filtro) && (!termo || `${a.nome} ${a.login}`.toLowerCase().includes(termo)),
    );
  }, [acessos, filtro, busca]);

  return (
    <div className="flex flex-col gap-6">
      <div className="flex flex-col gap-1">
        <h1 className="text-4xl">Log de acessos</h1>
        <p className="text-sm text-muted-foreground">
          Cada entrada e saída do sistema, e as tentativas de quem teve o acesso removido. No protótipo o log fica na memória e recomeça quando a API reinicia.
        </p>
      </div>

      {erro && <p className="aviso-erro">{erro}</p>}

      <Card className="gap-5 p-0">
        <div className="flex flex-wrap items-center justify-between gap-3 border-b border-border px-6 py-4">
          <Segmentado<Filtro>
            rotulo="Filtrar por resultado"
            valor={filtro}
            aoMudar={setFiltro}
            opcoes={[
              { valor: "todos", rotulo: "Todos", contagem: contagem("todos") },
              { valor: "entrou", rotulo: "Entradas", contagem: contagem("entrou") },
              { valor: "saiu", rotulo: "Saídas", contagem: contagem("saiu") },
              { valor: "barrado", rotulo: "Barrados", contagem: contagem("barrado") },
            ]}
          />
          <div className="relative w-full sm:w-72">
            <Search className="pointer-events-none absolute top-1/2 left-3 size-4 -translate-y-1/2 text-muted-foreground" />
            <Input aria-label="Buscar pessoa" placeholder="Buscar por nome ou login" className="pl-9" value={busca} onChange={(e) => setBusca(e.target.value)} />
          </div>
        </div>

        <div className="overflow-x-auto px-2 pb-2">
          <table className="w-full text-sm">
            <thead>
              <tr className="text-left text-[11px] tracking-wider text-muted-foreground uppercase">
                <th scope="col" className="px-4 py-2 font-semibold">Quando</th>
                <th scope="col" className="px-4 py-2 font-semibold">Pessoa</th>
                <th scope="col" className="px-4 py-2 font-semibold">O que aconteceu</th>
                <th scope="col" className="px-4 py-2 font-semibold">Como entrou</th>
                <th scope="col" className="px-4 py-2 font-semibold">IP</th>
              </tr>
            </thead>
            <tbody>
              {acessos === null && !erro &&
                Array.from({ length: 5 }, (_, i) => (
                  <tr key={i}>
                    {[28, 40, 20, 32, 20].map((w, j) => (
                      <td key={j} className="px-4 py-3"><Skeleton className="h-3.5" style={{ width: `${w * 4}px` }} /></td>
                    ))}
                  </tr>
                ))}
              {visiveis.map((a, i) => {
                const r = RESULTADO[a.resultado];
                const Icone = r.icone;
                return (
                  <tr key={`${a.em}-${a.login}-${i}`} className="border-t border-border/70 transition-colors hover:bg-secondary/50">
                    <td className="px-4 py-3 whitespace-nowrap text-muted-foreground tabular-nums">{formatoData.format(new Date(a.em))}</td>
                    <td className="px-4 py-3">
                      <span className="block font-semibold">{a.nome}</span>
                      <span className="block text-xs text-muted-foreground">{a.login}</span>
                    </td>
                    <td className="px-4 py-3">
                      <span className={cn("inline-flex items-center gap-1.5 rounded-md px-2 py-0.5 text-xs font-semibold ring-1", r.cor)}>
                        <Icone className="size-3.5" /> {r.rotulo}
                      </span>
                    </td>
                    <td className="px-4 py-3 text-muted-foreground">{a.origem}</td>
                    <td className="px-4 py-3 font-mono text-xs text-muted-foreground">{a.ip ?? "—"}</td>
                  </tr>
                );
              })}
              {acessos !== null && visiveis.length === 0 && (
                <tr><td colSpan={5} className="px-4 py-10 text-center text-muted-foreground">Nenhum acesso registrado.</td></tr>
              )}
            </tbody>
          </table>
        </div>
      </Card>
    </div>
  );
}
