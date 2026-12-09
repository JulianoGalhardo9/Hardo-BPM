/* Exportar dados da transação: para cada dado do pedido, a tabela e a coluna que o recebem. */
import { Code2, Sparkles } from "lucide-react";
import { useEffect, useRef, useState } from "react";
import type { Foco } from "../pages/ConstrutorEditor";
import { api, type Campo, type Exportacao, type ProblemaVerificacao, type Processo, type TabelaExportacao } from "@/api";
import { toast } from "@/components/ui/avisos";
import { Badge, Card, Checkbox, Input, Label } from "@/components/ui/basicos";
import { Button } from "@/components/ui/button";
import { Segmentado } from "@/components/ui/escolhas";
import { cn } from "@/lib/utils";
import { todosCampos } from "./util";

const SISTEMA: Record<string, string> = {
  $protocolo: "Protocolo",
  $processo: "Código do processo",
  $criado_em: "Data de criação",
  $status: "Status",
  $linha: "Nº da linha",
};
const SUGESTAO_SISTEMA: Record<string, string> = {
  $protocolo: "Protocolo",
  $processo: "Processo",
  $criado_em: "CriadoEm",
  $status: "Situacao",
  $linha: "Linha",
};
const CHAVES = new Set(["$protocolo", "$linha"]);

/** "Data do pedido" -> "DataDoPedido" */
function nomeColuna(rotulo: string) {
  return rotulo
    .normalize("NFKD")
    .replace(/[̀-ͯ]/g, "")
    .split(/[^A-Za-z0-9]+/)
    .filter(Boolean)
    .map((p) => p[0].toUpperCase() + p.slice(1).toLowerCase())
    .join("")
    .replace(/^(\d)/, "_$1")
    .slice(0, 100);
}

type Linha = { origem: string; rotulo: string; detalhe?: string };

function GrupoTabela({ titulo, descricao, destino, linhas, sugestaoTabela, problema, aoMudar }: {
  titulo: string;
  descricao: string;
  destino: TabelaExportacao;
  linhas: Linha[];
  sugestaoTabela: string;
  problema: boolean;
  aoMudar: (t: TabelaExportacao) => void;
}) {
  return (
    <Card className={cn("gap-4", problema && "ring-1 ring-destructive/40")}>
      <div className="flex flex-wrap items-end justify-between gap-3">
        <div>
          <h3 className="text-base font-semibold">{titulo}</h3>
          <p className="text-sm text-muted-foreground">{descricao}</p>
        </div>
        <div className="flex w-full max-w-sm flex-col gap-1.5">
          <Label className="text-xs text-muted-foreground">Tabela</Label>
          <Input value={destino.tabela} placeholder={sugestaoTabela}
            onChange={(e) => aoMudar({ ...destino, tabela: e.target.value.trim() })} />
        </div>
      </div>
      <div className="overflow-hidden rounded-lg border border-border">
        <div className="grid grid-cols-[minmax(0,1fr)_minmax(0,1fr)] bg-muted/60 px-4 py-2 text-xs font-semibold text-muted-foreground uppercase">
          <span>Dado do pedido</span><span>Coluna</span>
        </div>
        {linhas.map((l) => (
          <div key={l.origem} data-origem={l.origem}
            className="grid grid-cols-[minmax(0,1fr)_minmax(0,1fr)] items-center gap-3 border-t border-border px-4 py-2 transition-colors hover:bg-muted/40">
            <span className="flex min-w-0 items-center gap-2 text-sm">
              <span className="truncate">{l.rotulo}</span>
              {CHAVES.has(l.origem) && <Badge variant="sucesso">chave</Badge>}
              {l.detalhe && <span className="truncate text-xs text-muted-foreground">{l.detalhe}</span>}
            </span>
            <Input className="h-9" value={destino.colunas[l.origem] ?? ""} placeholder="não exportar"
              aria-label={`Coluna para ${l.rotulo}`}
              onChange={(e) => aoMudar({ ...destino, colunas: { ...destino.colunas, [l.origem]: e.target.value.trim() } })} />
          </div>
        ))}
      </div>
    </Card>
  );
}

export default function ExportarDados({ processo, problemas, foco, aoMudar }: {
  processo: Processo;
  problemas: ProblemaVerificacao[];
  foco?: Foco;
  aoMudar: (p: Processo) => void;
}) {
  const [sql, setSql] = useState<{ tabela: string; sql: string }[] | null>(null);
  const caixaProblemas = useRef<HTMLUListElement>(null);
  useEffect(() => {
    if (!foco?.n) return;
    const alvo = (foco.item && document.querySelector(`[data-origem="${CSS.escape(foco.item)}"]`)) || caixaProblemas.current;
    alvo?.scrollIntoView({ behavior: "smooth", block: "center" });
    alvo?.classList.remove("piscar");
    void (alvo as HTMLElement | null)?.offsetWidth; // recomeça a animação
    alvo?.classList.add("piscar");
  }, [foco?.n, foco?.item]);
  const exp = processo.exportacao;
  const mudar = (m: Partial<Exportacao>) => {
    setSql(null);
    aoMudar({ ...processo, exportacao: { ...exp, ...m } });
  };

  const campos = todosCampos(processo);
  const doFormulario = campos.filter((c) => !["informativo", "consulta", "tabela"].includes(c.tipo));
  const tabelas = campos.filter((c) => c.tipo === "tabela");
  const prefixo = `dbo.${processo.codigo.replace(".", "")}`;
  const vazia: TabelaExportacao = { tabela: "", colunas: {} };

  const linhasSistema = (chaves: string[]): Linha[] => chaves.map((k) => ({ origem: k, rotulo: SISTEMA[k] }));
  const linhaCampo = (c: Campo): Linha => ({
    origem: c.id, rotulo: c.rotulo, detalhe: c.tipo === "anexo" ? "nomes dos arquivos" : undefined,
  });

  const grupos = [
    {
      chave: "transacao", titulo: "Transação", descricao: "Uma linha por pedido, com a situação dele.",
      destino: exp.transacao, sugestao: `${prefixo}TRANSACAO`,
      linhas: linhasSistema(["$protocolo", "$processo", "$criado_em", "$status"]),
      salvar: (t: TabelaExportacao) => mudar({ transacao: t }),
    },
    {
      chave: "formulario", titulo: "Formulário", descricao: "As respostas do formulário.",
      destino: exp.formulario, sugestao: `${prefixo}FORMULARIO`,
      linhas: [...linhasSistema(["$protocolo"]), ...doFormulario.map(linhaCampo)],
      salvar: (t: TabelaExportacao) => mudar({ formulario: t }),
    },
    ...tabelas.map((t) => ({
      chave: t.id, titulo: `Tabela de itens: ${t.rotulo}`, descricao: "Uma linha para cada linha da tabela.",
      destino: exp.itens[t.id] ?? vazia, sugestao: `${prefixo}_${nomeColuna(t.rotulo).toUpperCase()}`,
      linhas: [...linhasSistema(["$protocolo", "$linha"]), ...t.colunas.map(linhaCampo)],
      salvar: (d: TabelaExportacao) => mudar({ itens: { ...exp.itens, [t.id]: d } }),
    })),
  ];

  /** Preenche só o que está vazio: nome da tabela e colunas a partir das perguntas. */
  const sugerir = () => {
    const completar = (g: (typeof grupos)[number]): TabelaExportacao => ({
      tabela: g.destino.tabela || g.sugestao,
      colunas: Object.fromEntries(g.linhas.map((l) => [
        l.origem, g.destino.colunas[l.origem] || SUGESTAO_SISTEMA[l.origem] || nomeColuna(l.rotulo),
      ])),
    });
    const [tr, fo, ...it] = grupos;
    mudar({
      transacao: completar(tr), formulario: completar(fo),
      itens: Object.fromEntries(it.map((g) => [g.chave, completar(g)])),
    });
    toast.success("Colunas sugeridas a partir das perguntas. Confira os nomes.");
  };

  const verSql = async () => {
    try {
      setSql(await api.previaExportacao(processo));
    } catch (e) {
      toast.error((e as Error).message);
    }
  };

  const meus = problemas.filter((p) => p.onde === "exportacao");

  return (
    <div className="flex flex-col gap-4">
      <Card className="gap-4">
        <div className="flex flex-wrap items-start justify-between gap-4">
          <label className="flex cursor-pointer items-start gap-3">
            <Checkbox checked={exp.habilitada} onCheckedChange={(v) => mudar({ habilitada: v === true })} className="mt-0.5" />
            <span>
              <span className="block font-medium">Exportar os dados deste processo</span>
              <span className="block text-sm text-muted-foreground">
                A cada mudança do pedido, os dados vão para as tabelas abaixo.
              </span>
            </span>
          </label>
          <div className="flex gap-2">
            <Button variant="outline" onClick={sugerir}><Sparkles /> Sugerir colunas</Button>
            <Button variant="outline" onClick={verSql}><Code2 /> Ver o SQL</Button>
          </div>
        </div>
        <div className="flex flex-col gap-1.5">
          <Label className="text-xs text-muted-foreground">Como gravar</Label>
          <Segmentado<Exportacao["estrategia"]> rotulo="Como gravar" valor={exp.estrategia}
            aoMudar={(v) => mudar({ estrategia: v })}
            opcoes={[
              { valor: "insert_update", rotulo: "Inserir e atualizar" },
              { valor: "multiplos_inserts", rotulo: "Só inserir (histórico)" },
            ]} />
          <p className="text-xs text-muted-foreground">
            {exp.estrategia === "insert_update"
              ? "Uma linha por pedido (pelo protocolo), atualizada a cada mudança."
              : "Uma linha nova a cada mudança do pedido."}
            {" "}Protótipo: os comandos são montados, mas nada é gravado no banco.
          </p>
        </div>
        {exp.habilitada && meus.length > 0 && (
          <ul ref={caixaProblemas} className="flex flex-col gap-1 rounded-lg border border-destructive/30 bg-destructive/5 p-3 text-sm text-destructive">
            {meus.map((p, i) => <li key={i}>{p.mensagem.replace(/^Exportação:?\s*/, "")}</li>)}
          </ul>
        )}
      </Card>

      {sql && (
        <Card className="gap-3">
          <div className="flex items-center justify-between">
            <h3 className="text-base font-semibold">SQL que seria executado</h3>
            <button type="button" className="text-xs text-muted-foreground hover:text-foreground" onClick={() => setSql(null)}>Fechar</button>
          </div>
          {sql.length === 0 ? (
            <p className="text-sm text-muted-foreground">Nenhuma tabela pronta: preencha a tabela e a coluna do protocolo.</p>
          ) : sql.map((c, i) => (
            <pre key={i} className="rounded-lg bg-zinc-950 p-4 text-xs leading-relaxed break-words whitespace-pre-wrap text-zinc-100">{c.sql}</pre>
          ))}
          <p className="text-xs text-muted-foreground">Cada @nome é enviado como parâmetro, nunca escrito dentro do SQL.</p>
        </Card>
      )}

      <div className={cn("flex flex-col gap-4 transition-opacity", !exp.habilitada && "opacity-60")}>
        {grupos.map((g) => (
          <GrupoTabela key={g.chave} titulo={g.titulo} descricao={g.descricao} destino={g.destino}
            linhas={g.linhas} sugestaoTabela={g.sugestao} problema={false} aoMudar={g.salvar} />
        ))}
      </div>
    </div>
  );
}
