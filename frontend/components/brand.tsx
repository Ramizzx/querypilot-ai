import Link from "next/link";
import { ChartNoAxesCombined } from "lucide-react";

export function Brand({ href = "/", dark = false }: { href?: string; dark?: boolean }) {
  return (
    <Link href={href} className={"brand" + (dark ? " brand-dark" : "")}>
      <span className="brand-symbol"><ChartNoAxesCombined size={19} strokeWidth={2.35} /></span>
      <span>QueryPilot<span className="brand-ai"> AI</span></span>
    </Link>
  );
}
