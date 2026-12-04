import type { ReactNode } from "react";
import { CircleAlert, CircleCheck, Info, TriangleAlert } from "lucide-react";
import { cn } from "@/lib/utils";

type AlertTone = "error" | "success" | "info" | "warning";

const STYLES: Record<AlertTone, { box: string; icon: string; Icon: typeof Info }> = {
  error: { box: "border-danger/25 bg-danger-soft text-[#7d1a15]", icon: "text-danger", Icon: CircleAlert },
  success: { box: "border-ok/25 bg-ok-soft text-[#07504a]", icon: "text-ok", Icon: CircleCheck },
  info: { box: "border-royal-200 bg-royal-50 text-marine-800", icon: "text-royal-600", Icon: Info },
  warning: { box: "border-warn/30 bg-warn-soft text-[#5f3f00]", icon: "text-warn", Icon: TriangleAlert },
};

export function Alert({
  tone = "info",
  title,
  children,
  className,
  action,
}: {
  tone?: AlertTone;
  title?: string;
  children?: ReactNode;
  className?: string;
  action?: ReactNode;
}) {
  const { box, icon, Icon } = STYLES[tone];
  return (
    <div
      role={tone === "error" ? "alert" : "status"}
      className={cn("flex items-start gap-3 rounded-control border p-3.5 text-sm", box, className)}
    >
      <Icon className={cn("mt-0.5 size-[18px] shrink-0", icon)} aria-hidden />
      <div className="min-w-0 flex-1">
        {title ? <p className="font-semibold">{title}</p> : null}
        {children ? <div className={cn(title && "mt-0.5")}>{children}</div> : null}
      </div>
      {action}
    </div>
  );
}
