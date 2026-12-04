import {
  Building2,
  Calculator,
  FileSearch,
  LayoutDashboard,
  Landmark,
  PenLine,
  ShieldCheck,
  TrendingUp,
  UserRound,
  type LucideIcon,
} from "lucide-react";
import type { Messages } from "@/lib/i18n";

export interface NavItem {
  href: string;
  label: string;
  icon: LucideIcon;
  exact?: boolean;
}

export interface NavGroups {
  main: NavItem[];
  modules: NavItem[];
  secondary: NavItem[];
}

export function getNavItems(messages: Messages): NavGroups {
  return {
    main: [
      { href: "/dashboard", label: messages.sidebar.overview, icon: LayoutDashboard, exact: true },
      { href: "/dashboard/appels-offres", label: messages.sidebar.tenders, icon: Landmark },
      { href: "/dashboard/analyses", label: messages.sidebar.analyses, icon: FileSearch },
      { href: "/dashboard/entreprises", label: messages.sidebar.companies, icon: Building2 },
    ],
    modules: [
      { href: "/dashboard/redaction", label: messages.sidebar.drafting, icon: PenLine },
      { href: "/dashboard/chiffrage", label: messages.sidebar.pricing, icon: Calculator },
      { href: "/dashboard/conformite", label: messages.sidebar.compliance, icon: ShieldCheck },
      { href: "/dashboard/prediction", label: messages.sidebar.prediction, icon: TrendingUp },
    ],
    secondary: [{ href: "/dashboard/compte", label: messages.sidebar.account, icon: UserRound }],
  };
}

export function isActive(pathname: string, item: NavItem): boolean {
  return item.exact ? pathname === item.href : pathname === item.href || pathname.startsWith(`${item.href}/`);
}
