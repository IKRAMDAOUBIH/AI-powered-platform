"use client";

import Link from "next/link";
import { ExternalLink, FileText, Pencil, Trash2 } from "lucide-react";
import { Badge } from "@/components/ui/badge";
import { Button, buttonClasses } from "@/components/ui/button";
import { Dialog } from "@/components/ui/dialog";
import { SelectField } from "@/components/ui/fields";
import { RelevanceBar } from "@/components/ui/relevance-bar";
import { FOLLOW_UP_LABELS, FOLLOW_UP_ORDER, FOLLOW_UP_TONES, TENDER_TYPE_LABELS } from "@/lib/labels";
import { formatDate, formatMAD } from "@/lib/utils";
import type { Company, FollowUp, Tender } from "@/types/api";

function Row({ label, children }: { label: string; children: React.ReactNode }) {
  return (
    <div className="grid grid-cols-[8rem_1fr] gap-3 py-2.5 text-sm">
      <dt className="text-muted">{label}</dt>
      <dd className="min-w-0 break-words text-ink">{children}</dd>
    </div>
  );
}

export function TenderDetailDrawer({
  tender,
  companies,
  onClose,
  onEdit,
  onDelete,
  onFollowUpChange,
  busy,
}: {
  tender: Tender | null;
  companies: Company[];
  onClose: () => void;
  onEdit: (tender: Tender) => void;
  onDelete: (tender: Tender) => void;
  onFollowUpChange: (tender: Tender, status: FollowUp) => void;
  busy: boolean;
}) {
  const company = tender?.company_id != null ? companies.find((c) => c.id === tender.company_id) : undefined;

  return (
    <Dialog
      open={tender !== null}
      onClose={onClose}
      variant="drawer"
      title={tender?.title ?? "Appel d’offres"}
      description={tender?.reference ? `Référence ${tender.reference}` : undefined}
      footer={
        tender ? (
          <>
            <Button variant="ghost" icon={<Trash2 className="size-4 text-danger" aria-hidden />} onClick={() => onDelete(tender)}>
              Supprimer
            </Button>
            <Button variant="secondary" icon={<Pencil className="size-4" aria-hidden />} onClick={() => onEdit(tender)}>
              Modifier
            </Button>
          </>
        ) : null
      }
    >
      {tender ? (
        <div className="space-y-5">
          <div className="flex flex-wrap items-center gap-2">
            <Badge tone={FOLLOW_UP_TONES[tender.follow_up]}>{FOLLOW_UP_LABELS[tender.follow_up]}</Badge>
            {tender.type ? <Badge tone="neutral" dot={false}>{TENDER_TYPE_LABELS[tender.type]}</Badge> : null}
            {tender.domain ? <Badge tone="muted" dot={false}>{tender.domain}</Badge> : null}
          </div>

          <SelectField
            label="Suivi"
            value={tender.follow_up}
            disabled={busy}
            onChange={(event) => onFollowUpChange(tender, event.target.value as FollowUp)}
          >
            {FOLLOW_UP_ORDER.map((status) => (
              <option key={status} value={status}>
                {FOLLOW_UP_LABELS[status]}
              </option>
            ))}
          </SelectField>

          <dl className="divide-y divide-line border-y border-line">
            <Row label="Acheteur">{tender.buyer ?? "—"}</Row>
            <Row label="Région">{tender.region ?? "—"}</Row>
            {tender.execution_location ? <Row label="Lieu d’exécution">{tender.execution_location}</Row> : null}
            <Row label="Date limite">
              {tender.deadline ? formatDate(tender.deadline) : "—"}
              {tender.deadline_text ? <span className="block text-[13px] text-muted">{tender.deadline_text}</span> : null}
            </Row>
            <Row label="Budget estimé">{tender.estimated_budget != null ? formatMAD(Number(tender.estimated_budget)) : "—"}</Row>
            <Row label="Pertinence">
              {tender.relevance_score != null ? (
                <span className="block max-w-48">
                  <RelevanceBar score={tender.relevance_score} />
                  {tender.relevance_label ? <span className="mt-1 block text-[13px] text-muted">{tender.relevance_label}</span> : null}
                </span>
              ) : (
                "—"
              )}
            </Row>
            <Row label="Entreprise">{company?.name ?? "—"}</Row>
            <Row label="Source">{tender.source ?? "—"}</Row>
          </dl>

          {tender.notes ? (
            <section aria-label="Notes">
              <h3 className="text-sm font-semibold text-ink">Notes</h3>
              <p className="mt-1 text-sm whitespace-pre-line text-muted">{tender.notes}</p>
            </section>
          ) : null}

          <div className="flex flex-wrap gap-2">
            <Link
              href={`/dashboard/analyses?tender=${tender.id}`}
              className={buttonClasses("primary", "md")}
              onClick={onClose}
            >
              <FileText className="size-4" aria-hidden />
              <span className="ml-2">Dossier DCE ({tender.documents_count})</span>
            </Link>
            {tender.url ? (
              <a href={tender.url} target="_blank" rel="noopener noreferrer" className={buttonClasses("secondary", "md")}>
                <ExternalLink className="size-4" aria-hidden />
                <span className="ml-2">Consultation</span>
              </a>
            ) : null}
            {tender.dce_url ? (
              <a href={tender.dce_url} target="_blank" rel="noopener noreferrer" className={buttonClasses("secondary", "md")}>
                <ExternalLink className="size-4" aria-hidden />
                <span className="ml-2">Télécharger le DCE</span>
              </a>
            ) : null}
          </div>
        </div>
      ) : null}
    </Dialog>
  );
}
