import { cva, type VariantProps } from "class-variance-authority";
import { Checkbox as CheckboxPrimitive, Label as LabelPrimitive } from "radix-ui";
import { Check } from "lucide-react";
import type { ComponentProps } from "react";
import { cn } from "@/lib/utils";

export function Input({ className, type, ...props }: ComponentProps<"input">) {
  return (
    <input
      type={type}
      data-slot="input"
      className={cn(
        "h-10 w-full min-w-0 rounded-lg border border-input bg-card px-3 shadow-xs text-[15px] transition-[border-color,box-shadow] duration-150 outline-none",
        "placeholder:text-muted-foreground/80 hover:border-zinc-300 focus-visible:border-primary focus-visible:ring-[3px] focus-visible:ring-primary/15",
        "disabled:cursor-not-allowed disabled:opacity-50 read-only:bg-muted/50 read-only:text-muted-foreground",
        "aria-invalid:border-destructive",
        className,
      )}
      {...props}
    />
  );
}

export function Textarea({ className, ...props }: ComponentProps<"textarea">) {
  return (
    <textarea
      data-slot="textarea"
      className={cn(
        "min-h-20 w-full rounded-lg border border-input bg-card px-3 py-2 shadow-xs text-[15px] transition-[border-color,box-shadow] outline-none",
        "placeholder:text-muted-foreground/80 hover:border-zinc-300 focus-visible:border-primary focus-visible:ring-[3px] focus-visible:ring-primary/15",
        className,
      )}
      {...props}
    />
  );
}

export function Label({ className, ...props }: ComponentProps<typeof LabelPrimitive.Root>) {
  return (
    <LabelPrimitive.Root
      data-slot="label"
      className={cn("flex items-center gap-2 text-sm font-medium text-foreground/85 select-none", className)}
      {...props}
    />
  );
}

export function Checkbox({ className, ...props }: ComponentProps<typeof CheckboxPrimitive.Root>) {
  return (
    <CheckboxPrimitive.Root
      data-slot="checkbox"
      className={cn(
        "peer size-[18px] shrink-0 border border-input bg-card rounded-[5px] transition-colors outline-none",
        "focus-visible:ring-[3px] focus-visible:ring-ring/40 data-[state=checked]:bg-primary data-[state=checked]:border-primary data-[state=checked]:text-white",
        className,
      )}
      {...props}
    >
      <CheckboxPrimitive.Indicator className="flex items-center justify-center animate-in zoom-in-50 duration-150">
        <Check className="size-3.5" strokeWidth={3} />
      </CheckboxPrimitive.Indicator>
    </CheckboxPrimitive.Root>
  );
}

const badgeVariants = cva(
  "inline-flex items-center gap-1 px-2 py-0.5 text-xs font-semibold whitespace-nowrap rounded-md [&_svg]:size-3",
  {
    variants: {
      variant: {
        default: "bg-secondary text-secondary-foreground",
        forte: "bg-primary text-primary-foreground",
        taffy: "bg-primary text-primary-foreground",
        outline: "border border-border text-muted-foreground",
        destructive: "bg-destructive/10 text-destructive",
        aviso: "bg-primary/20 text-aviso",
        sucesso: "bg-primary/10 text-primary",
      },
    },
    defaultVariants: { variant: "default" },
  },
);

export function Badge({ className, variant, ...props }: ComponentProps<"span"> & VariantProps<typeof badgeVariants>) {
  return <span data-slot="badge" className={cn(badgeVariants({ variant }), className)} {...props} />;
}

export function Skeleton({ className, ...props }: ComponentProps<"div">) {
  return <div data-slot="skeleton" className={cn("animate-pulse bg-muted rounded-md", className)} {...props} />;
}

export function Card({ className, ...props }: ComponentProps<"section">) {
  return (
    <section
      data-slot="card"
      className={cn("bg-card text-card-foreground border border-border rounded-xl p-6 flex flex-col gap-4 shadow-xs", className)}
      {...props}
    />
  );
}

export function Avatar({ nome, className }: { nome: string; className?: string }) {
  const partes = nome.trim().split(/\s+/);
  const ini = ((partes[0]?.[0] ?? "") + (partes.length > 1 ? partes[partes.length - 1][0] : "")).toUpperCase();
  return (
    <span
      aria-hidden="true"
      className={cn("inline-flex size-9 shrink-0 items-center justify-center bg-primary text-[13px] font-semibold text-white rounded-md", className)}
    >
      {ini}
    </span>
  );
}
