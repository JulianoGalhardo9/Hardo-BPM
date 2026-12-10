import { KeyRound, LoaderCircle } from "lucide-react";
import { useState, type FormEvent } from "react";
import { api, type Usuario } from "../api";
import { Marca } from "../components/Marca";
import { Card, Input, Label } from "@/components/ui/basicos";
import { Button } from "@/components/ui/button";
import { toast } from "@/components/ui/avisos";

/**
 * Trocar a senha. Obrigatória (tela cheia) quando a senha é provisória, definida por um admin;
 * opcional pelo menu Configurações › Trocar senha.
 */
export default function TrocarSenha({ usuario, obrigatoria = false, aoTrocar, aoSair }: {
  usuario: Usuario;
  obrigatoria?: boolean;
  aoTrocar: (u: Usuario) => void;
  aoSair?: () => void;
}) {
  const [atual, setAtual] = useState("");
  const [nova, setNova] = useState("");
  const [confirmacao, setConfirmacao] = useState("");
  const [erro, setErro] = useState<string | null>(null);
  const [salvando, setSalvando] = useState(false);

  const salvar = async (e: FormEvent) => {
    e.preventDefault();
    setErro(null);
    if (nova !== confirmacao) {
      setErro("As duas senhas novas não são iguais.");
      return;
    }
    setSalvando(true);
    try {
      const u = await api.trocarSenha(atual, nova);
      toast.success("Senha trocada.");
      setAtual(""); setNova(""); setConfirmacao("");
      aoTrocar(u);
    } catch (err) {
      setErro((err as Error).message);
    } finally {
      setSalvando(false);
    }
  };

  const formulario = !usuario.tem_senha ? (
    <p className="text-sm text-muted-foreground">
      Sua conta entra pelo login da empresa, então não há senha para trocar aqui.
    </p>
  ) : (
    <form onSubmit={salvar} className="flex flex-col gap-4">
      {erro && <p role="alert" className="rounded-lg border border-destructive/30 bg-destructive/5 px-3 py-2.5 text-sm text-destructive">{erro}</p>}
      <div className="flex flex-col gap-1.5">
        <Label htmlFor="senha-atual">{obrigatoria ? "Senha provisória" : "Senha atual"}</Label>
        <Input id="senha-atual" type="password" required autoComplete="current-password" value={atual} onChange={(e) => setAtual(e.target.value)} />
      </div>
      <div className="flex flex-col gap-1.5">
        <Label htmlFor="senha-nova">Nova senha</Label>
        <Input id="senha-nova" type="password" required autoComplete="new-password" aria-describedby="senha-nova-ajuda"
          value={nova} onChange={(e) => setNova(e.target.value)} />
        <p id="senha-nova-ajuda" className="text-xs text-muted-foreground">Pelo menos 8 caracteres, com letras e números.</p>
      </div>
      <div className="flex flex-col gap-1.5">
        <Label htmlFor="senha-confirma">Repita a nova senha</Label>
        <Input id="senha-confirma" type="password" required autoComplete="new-password" value={confirmacao} onChange={(e) => setConfirmacao(e.target.value)} />
      </div>
      <div className="flex flex-wrap items-center justify-end gap-2">
        {obrigatoria && aoSair && <Button type="button" variant="ghost" onClick={aoSair}>Sair</Button>}
        <Button type="submit" disabled={salvando}>
          {salvando ? <LoaderCircle className="animate-spin" /> : <KeyRound />} Trocar senha
        </Button>
      </div>
    </form>
  );

  if (!obrigatoria) {
    return (
      <div className="mx-auto flex max-w-md flex-col gap-6">
        <div className="flex flex-col gap-1">
          <h1 className="text-2xl font-semibold tracking-tight">Trocar senha</h1>
          <p className="text-sm text-muted-foreground">{usuario.nome} · {usuario.email ?? usuario.login}</p>
        </div>
        <Card className="p-6">{formulario}</Card>
      </div>
    );
  }
  return (
    <main className="flex min-h-dvh items-center justify-center bg-zinc-50 px-4 py-12">
      <Card className="flex w-full max-w-[400px] flex-col gap-6 p-8">
        <div className="flex flex-col items-center gap-3 text-center">
          <Marca compacta className="[&>img]:size-11 [&>img]:rounded-xl" />
          <h1 className="text-xl font-semibold tracking-tight">Crie a sua senha</h1>
          <p className="text-sm text-muted-foreground">
            Olá, {usuario.nome.split(" ")[0]}. Você entrou com uma senha provisória: escolha uma senha sua para continuar.
          </p>
        </div>
        {formulario}
      </Card>
    </main>
  );
}
