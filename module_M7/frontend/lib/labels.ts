import type { BadgeTone } from "@/components/ui/badge";
import type { DocumentKind, FollowUp, TenderType } from "@/types/api";

export const FOLLOW_UP_LABELS: Record<FollowUp, string> = {
  a_etudier: "À étudier",
  en_preparation: "En préparation",
  depose: "Déposé",
  cloture: "Clôturé",
};

export const FOLLOW_UP_TONES: Record<FollowUp, BadgeTone> = {
  a_etudier: "neutral",
  en_preparation: "info",
  depose: "success",
  cloture: "muted",
};

export const FOLLOW_UP_ORDER: FollowUp[] = ["a_etudier", "en_preparation", "depose", "cloture"];

export const TENDER_TYPE_LABELS: Record<TenderType, string> = {
  travaux: "Travaux",
  fournitures: "Fournitures",
  services: "Services",
};

export const DOCUMENT_KIND_LABELS: Record<DocumentKind, string> = {
  RC: "Règlement de consultation",
  CPS: "Cahier des prescriptions spéciales",
  AE: "Acte d’engagement",
  BPDE: "Bordereau des prix",
  ANNEXES: "Annexes et plans",
};

export const DOCUMENT_KIND_SHORT: Record<DocumentKind, string> = {
  RC: "RC",
  CPS: "CPS",
  AE: "AE",
  BPDE: "BPDE",
  ANNEXES: "Annexes",
};
