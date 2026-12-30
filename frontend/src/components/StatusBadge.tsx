import type { TomBadge } from "../domain/formatters";
import { CheckCircleIcon, ClockIcon, WarningIcon, XCircleIcon } from "./Icons";

interface StatusBadgeProps {
  rotulo: string;
  tom: TomBadge;
  icone: "check" | "clock" | "warn" | "x";
}

export function StatusBadge({ rotulo, tom, icone }: StatusBadgeProps) {
  const Icon =
    icone === "check"
      ? CheckCircleIcon
      : icone === "clock"
        ? ClockIcon
        : icone === "warn"
          ? WarningIcon
          : XCircleIcon;
  return (
    <span className={`badge badge-${tom}`}>
      <Icon size={16} />
      <span>{rotulo}</span>
    </span>
  );
}
