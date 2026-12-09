/* Busca rápida (Ctrl+K): processos, pedidos, telas e protocolo, de qualquer lugar. */
import { Dialog as DialogPrimitive } from "radix-ui";
import { FileText, Hash, type LucideIcon } from "lucide-react";
import { useEffect, useState } from "react";
import { useNavigate } from "react-router-dom";
import { api, type PedidoResumo, type ProcessoResumo } from "@/api";
import { Atalho, Command, CommandEmpty, CommandGroup, CommandInput, CommandItem, CommandList } from "@/components/ui/comando";

export type ItemNavegacao = { rotulo: string; para: string; icone: LucideIcon };

export function BuscaRapida({ aberta, aoMudar, telas }: {
  aberta: boolean;
  aoMudar: (v: boolean) => void;
  telas: ItemNavegacao[];
}) {
  const navigate = useNavigate();
  const [processos, setProcessos] = useState<ProcessoResumo[]>([]);
  const [pedidos, setPedidos] = useState<PedidoResumo[]>([]);
  const [texto, setTexto] = useState("");

  useEffect(() => {
    if (!aberta) return;
    setTexto("");
    api.processos().then(setProcessos).catch(() => undefined);
    api.meusPedidos().then(setPedidos).catch(() => undefined);
  }, [aberta]);

  const ir = (para: string) => {
    aoMudar(false);
    navigate(para);
  };
  const protocolo = texto.replace(/\D/g, "");

  return (
    <DialogPrimitive.Root open={aberta} onOpenChange={aoMudar}>
      <DialogPrimitive.Portal>
        <DialogPrimitive.Overlay className="fixed inset-0 z-50 bg-black/30 backdrop-blur-[2px] data-[state=open]:animate-in data-[state=open]:fade-in-0 data-[state=closed]:animate-out data-[state=closed]:fade-out-0" />
        <DialogPrimitive.Content className="fixed top-[18%] left-1/2 z-50 w-[calc(100%-2rem)] max-w-xl -translate-x-1/2 overflow-hidden border border-border bg-popover shadow-2xl rounded-xl data-[state=open]:animate-in data-[state=open]:fade-in-0 data-[state=open]:zoom-in-95 data-[state=open]:slide-in-from-top-4 data-[state=closed]:animate-out data-[state=closed]:fade-out-0 data-[state=closed]:zoom-out-95 duration-200">
          <DialogPrimitive.Title className="sr-only">Busca rápida</DialogPrimitive.Title>
          <DialogPrimitive.Description className="sr-only">Busque processos, pedidos e telas</DialogPrimitive.Description>
          <Command>
            <CommandInput placeholder="Buscar processo, pedido ou tela…" value={texto} onValueChange={setTexto} />
            <CommandList>
              <CommandEmpty>Nada encontrado.</CommandEmpty>
              {protocolo.length >= 4 && (
                <CommandGroup heading="Protocolo">
                  <CommandItem value={`protocolo ${protocolo}`} onSelect={() => ir(`/pedidos/${protocolo}`)}>
                    <Hash /> Abrir pedido #{protocolo}
                  </CommandItem>
                </CommandGroup>
              )}
              {processos.length > 0 && (
                <CommandGroup heading="Abrir solicitação">
                  {processos.map((p) => (
                    <CommandItem key={p.codigo} value={`${p.codigo} ${p.nome} ${p.area}`} onSelect={() => ir(`/processos/${encodeURIComponent(p.codigo)}`)}>
                      <FileText />
                      <span className="flex-1">{p.nome}</span>
                      <span className="text-xs text-muted-foreground">{p.codigo}</span>
                    </CommandItem>
                  ))}
                </CommandGroup>
              )}
              {pedidos.length > 0 && (
                <CommandGroup heading="Meus pedidos">
                  {pedidos.slice(0, 6).map((p) => (
                    <CommandItem key={p.protocolo} value={`${p.protocolo} ${p.nome_processo}`} onSelect={() => ir(`/pedidos/${p.protocolo}`)}>
                      <Hash />
                      <span className="flex-1">{p.nome_processo}</span>
                      <span className="text-xs text-muted-foreground">#{p.protocolo}</span>
                    </CommandItem>
                  ))}
                </CommandGroup>
              )}
              <CommandGroup heading="Ir para">
                {telas.map((t) => (
                  <CommandItem key={t.para} value={`tela ${t.rotulo}`} onSelect={() => ir(t.para)}>
                    <t.icone /> {t.rotulo}
                  </CommandItem>
                ))}
              </CommandGroup>
            </CommandList>
            <div className="flex items-center gap-3 border-t border-border px-3 py-2 text-[11px] text-muted-foreground">
              <span className="flex items-center gap-1"><Atalho>↑↓</Atalho> navegar</span>
              <span className="flex items-center gap-1"><Atalho>Enter</Atalho> abrir</span>
              <span className="flex items-center gap-1"><Atalho>Esc</Atalho> fechar</span>
            </div>
          </Command>
        </DialogPrimitive.Content>
      </DialogPrimitive.Portal>
    </DialogPrimitive.Root>
  );
}
