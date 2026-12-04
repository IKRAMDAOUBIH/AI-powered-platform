"use client";

import { useId, useRef, useState, type DragEvent } from "react";
import { FileText, UploadCloud, X } from "lucide-react";
import { Alert } from "@/components/ui/alert";
import { cn, formatBytes } from "@/lib/utils";

/**
 * Limites alignées sur le Backend (app/services/storage.py : extensions autorisées ;
 * MAX_UPLOAD_MB, 25 par défaut). Le Backend reste l’autorité : il revérifie tout.
 */
export const ACCEPTED_EXTENSIONS = [
  ".pdf", ".doc", ".docx", ".xls", ".xlsx", ".pptx", ".zip", ".rar", ".png", ".jpg", ".jpeg", ".txt", ".csv",
] as const;
export const MAX_FILE_SIZE = 25 * 1024 * 1024;

interface Rejection {
  name: string;
  reason: string;
}

function extensionOf(name: string): string {
  const dot = name.lastIndexOf(".");
  return dot === -1 ? "" : name.slice(dot).toLowerCase();
}

export function FileDropzone({
  files,
  onFilesChange,
}: {
  files: File[];
  onFilesChange: (files: File[]) => void;
}) {
  const inputId = useId();
  const inputRef = useRef<HTMLInputElement>(null);
  const [dragging, setDragging] = useState(false);
  const [rejections, setRejections] = useState<Rejection[]>([]);

  const addFiles = (incoming: FileList | File[]) => {
    const accepted: File[] = [];
    const rejected: Rejection[] = [];
    for (const file of Array.from(incoming)) {
      if (!(ACCEPTED_EXTENSIONS as readonly string[]).includes(extensionOf(file.name))) {
        rejected.push({ name: file.name, reason: "Format non pris en charge." });
      } else if (file.size > MAX_FILE_SIZE) {
        rejected.push({ name: file.name, reason: `Fichier trop volumineux (${formatBytes(MAX_FILE_SIZE)} maximum).` });
      } else if (file.size === 0) {
        rejected.push({ name: file.name, reason: "Le fichier est vide." });
      } else if (files.some((existing) => existing.name === file.name && existing.size === file.size)) {
        rejected.push({ name: file.name, reason: "Fichier déjà sélectionné." });
      } else {
        accepted.push(file);
      }
    }
    setRejections(rejected);
    if (accepted.length > 0) onFilesChange([...files, ...accepted]);
  };

  const onDrop = (event: DragEvent<HTMLLabelElement>) => {
    event.preventDefault();
    setDragging(false);
    addFiles(event.dataTransfer.files);
  };

  return (
    <div className="space-y-4">
      <label
        htmlFor={inputId}
        onDragOver={(event) => {
          event.preventDefault();
          setDragging(true);
        }}
        onDragLeave={() => setDragging(false)}
        onDrop={onDrop}
        className={cn(
          "flex cursor-pointer flex-col items-center rounded-panel border-2 border-dashed px-6 py-10 text-center transition-colors focus-within:outline-2 focus-within:outline-offset-2 focus-within:outline-royal-600",
          dragging ? "border-royal-600 bg-royal-50" : "border-line-strong bg-canvas/50 hover:border-marine-400 hover:bg-canvas",
        )}
      >
        <UploadCloud className="size-8 text-royal-600" aria-hidden />
        <span className="mt-3 text-[15px] font-semibold text-ink">Glissez vos documents ici ou parcourez vos fichiers</span>
        <span className="mt-1 text-sm text-muted">
          PDF, Word, Excel, ZIP, images… — {formatBytes(MAX_FILE_SIZE)} maximum par fichier
        </span>
        <input
          ref={inputRef}
          id={inputId}
          type="file"
          multiple
          accept={ACCEPTED_EXTENSIONS.join(",")}
          className="sr-only"
          onChange={(event) => {
            if (event.target.files) addFiles(event.target.files);
            event.target.value = "";
          }}
        />
      </label>

      {rejections.length > 0 ? (
        <Alert tone="error" title="Certains fichiers n’ont pas été ajoutés">
          <ul className="mt-1 list-disc space-y-0.5 pl-5">
            {rejections.map((rejection) => (
              <li key={rejection.name}>
                <span className="font-medium">{rejection.name}</span> : {rejection.reason}
              </li>
            ))}
          </ul>
        </Alert>
      ) : null}

      {files.length > 0 ? (
        <ul className="divide-y divide-line rounded-control border border-line bg-white">
          {files.map((file) => (
            <li key={`${file.name}-${file.size}`} className="flex items-center gap-3 px-3.5 py-2.5">
              <FileText className="size-4 shrink-0 text-muted" aria-hidden />
              <div className="min-w-0 flex-1">
                <p className="truncate text-sm font-medium text-ink">{file.name}</p>
                <p className="text-[13px] text-muted">{formatBytes(file.size)}</p>
              </div>
              <button
                type="button"
                onClick={() => onFilesChange(files.filter((candidate) => candidate !== file))}
                className="rounded-md p-1.5 text-muted hover:bg-slate-soft hover:text-danger"
                aria-label={`Retirer ${file.name}`}
              >
                <X className="size-4" aria-hidden />
              </button>
            </li>
          ))}
        </ul>
      ) : null}
    </div>
  );
}
