/* Avisos (toasts) da marca: entram deslizando, empilham e somem sozinhos. */
import { Toaster as Sonner, toast } from "sonner";

export function Avisos() {
  return (
    <Sonner
      position="bottom-right"
      duration={4000}
      closeButton
      toastOptions={{
        classNames: {
          toast:
            "!rounded-xl !border !border-border !bg-card !text-foreground !font-sans !shadow-[0_12px_32px_-8px_rgba(15,23,42,0.25)]",
          title: "!text-sm !font-medium",
          description: "!text-muted-foreground",
          success: "[&_[data-icon]]:!text-primary",
          error: "!border-destructive/40 [&_[data-icon]]:!text-destructive",
          closeButton: "!bg-card !border-border",
        },
      }}
    />
  );
}

export { toast };
