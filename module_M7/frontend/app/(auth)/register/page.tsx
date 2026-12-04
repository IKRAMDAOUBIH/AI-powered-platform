import type { Metadata } from "next";
import { RegisterForm } from "@/components/forms/register-form";

export const metadata: Metadata = { title: "Inscription" };

export default function RegisterPage() {
  return <RegisterForm />;
}
