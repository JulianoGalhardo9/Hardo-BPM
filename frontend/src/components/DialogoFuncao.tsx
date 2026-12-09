/* Criar ou editar uma função (nome, se tem subfunção e pessoas). Usado na tela Usuários e no construtor. */
import { useEffect, useState, type FormEvent } from "react";
import { api, type Funcao, type UsuarioAdmin } from "@/api";
import { toast } from "@/components/ui/avisos";
import { Input, Label } from "@/components/ui/basicos";
import { Button } from "@/components/ui/button";
import { Segmentado, SelecaoMultipla } from "@/components/ui/escolhas";
import { Dialog, DialogContent } from "@/components/ui/sobreposicoes";

export function DialogoFuncao({ aberto, funcao, usuarios, aoFechar, aoSalvar }: {
  aberto: boolean;
  funcao?: Funcao | null; // vazio = nova
  usuarios: UsuarioAdmin[];
  aoFechar: () => void;
  aoSalvar: (f: Funcao) => void;
}) {
  const [nome, setNome] = useState("");
  const [membros, setMembros] = useState<string[]>([]);
  const [temSubfuncao, setTemSubfuncao] = useState<"sim" | "nao">("nao");
  const [ocupado, setOcupado] = useState(false);

  useEffect(() => {
    if (aberto) {
      setNome(funcao?.nome ?? "");
      setMembros(funcao?.membros ?? []);
      setTemSubfuncao(funcao?.tem_subfuncao ? "sim" : "nao");
    }
  }, [aberto, funcao]);

  const salvar = async (e: FormEvent) => {
    e.preventDefault();
    setOcupado(true);
    try {
      const f = funcao
        ? await api.alterarFuncao(funcao.id, nome.trim(), membros, temSubfuncao === "sim")
        : await api.criarFuncao(nome.trim(), membros, temSubfuncao === "sim");
      toast.success(funcao ? `Função “${f.nome}” salva.` : `Função “${f.nome}” criada.`);
      aoSalvar(f);
    } catch (err) {
      toast.error((err as Error).message);
    } finally {
      setOcupado(false);
    }
  };

  return (
    <Dialog open={aberto} onOpenChange={(v) => !v && aoFechar()}>
      <DialogContent titulo={funcao ? "Editar função" : "Nova função"} className="max-w-lg">
        <form onSubmit={salvar} className="flex flex-col gap-5">
          <div className="flex flex-col gap-2">
            <Label htmlFor="funcao-nome">Nome</Label>
            <Input id="funcao-nome" required autoFocus minLength={2} maxLength={60}
              placeholder="Ex.: Gerência Regional" value={nome} onChange={(e) => setNome(e.target.value)} />
          </div>
          <div className="flex flex-col gap-2">
            <Label>Esta função tem subfunção?</Label>
            <Segmentado<"sim" | "nao"> rotulo="Esta função tem subfunção?" valor={temSubfuncao} aoMudar={setTemSubfuncao}
              opcoes={[{ valor: "nao", rotulo: "Não" }, { valor: "sim", rotulo: "Sim" }]} />
          </div>
          <div className="flex flex-col gap-2">
            <Label>Pessoas</Label>
            <SelecaoMultipla
              placeholder="Escolher pessoas…"
              opcoes={usuarios.map((u) => ({ valor: u.login, rotulo: u.nome }))}
              valores={membros}
              aoMudar={setMembros}
            />
          </div>
          <div className="flex justify-end gap-2 pt-2">
            <Button type="button" variant="ghost" onClick={aoFechar}>Cancelar</Button>
            <Button type="submit" disabled={ocupado || nome.trim().length < 2}>
              {funcao ? "Salvar" : "Criar função"}
            </Button>
          </div>
        </form>
      </DialogContent>
    </Dialog>
  );
}
