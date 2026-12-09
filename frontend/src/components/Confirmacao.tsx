/* Confirmação de uma ação importante (remover, apagar, publicar). */
import { Button } from "@/components/ui/button";
import { Dialog, DialogContent } from "@/components/ui/sobreposicoes";

export function Confirmacao({ aberto, titulo, texto, botao, ocupado = false, perigo = true, icone, aoConfirmar, aoFechar }: {
  aberto: boolean;
  titulo: string;
  texto: string;
  botao: string;
  ocupado?: boolean;
  /** false: botão normal (ação que não apaga nada, como publicar). */
  perigo?: boolean;
  icone?: React.ReactNode;
  aoConfirmar: () => void;
  aoFechar: () => void;
}) {
  return (
    <Dialog open={aberto} onOpenChange={(v) => !v && aoFechar()}>
      <DialogContent titulo={titulo} className="max-w-md">
        <p className="text-sm text-muted-foreground">{texto}</p>
        <div className="flex justify-end gap-2 pt-4">
          <Button variant="ghost" onClick={aoFechar}>Cancelar</Button>
          <Button variant={perigo ? "destructive" : "default"} disabled={ocupado} onClick={aoConfirmar}>{icone}{botao}</Button>
        </div>
      </DialogContent>
    </Dialog>
  );
}
