import type { Metadata } from "next";
import { AccountView } from "@/components/dashboard/account-view";

export const metadata: Metadata = { title: "Mon compte" };

export default function AccountPage() {
  return <AccountView />;
}
