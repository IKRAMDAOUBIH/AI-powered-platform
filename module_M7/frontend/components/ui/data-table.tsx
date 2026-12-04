"use client";

import { useState, type ReactNode } from "react";
import { ArrowDown, ArrowUp, ChevronLeft, ChevronRight, ChevronsUpDown } from "lucide-react";
import { cn } from "@/lib/utils";

export interface Column<T> {
  key: string;
  header: string;
  cell: (row: T) => ReactNode;
  /** Valeur de tri ; sans cette propriété la colonne n’est pas triable. */
  sortValue?: (row: T) => string | number;
  align?: "left" | "right";
  /** Colonne masquée sous 768 px pour garder le tableau lisible sur mobile. */
  hideOnMobile?: boolean;
  /** Cellule principale : rendue comme un bouton quand `onRowClick` est défini. */
  primary?: boolean;
}

export interface SortState {
  key: string;
  direction: "asc" | "desc";
}

/** Mode « serveur » : tri et pagination pilotés par l’API (le tableau n’affiche que la page reçue). */
export interface RemoteControls {
  /** Page courante, à partir de 1. */
  page: number;
  pageSize: number;
  total: number;
  onPageChange: (page: number) => void;
  sort: SortState | null;
  onSortChange: (sort: SortState) => void;
  /** Rechargement en cours : le tableau reste affiché, atténué. */
  loading?: boolean;
}

interface DataTableProps<T> {
  caption: string;
  rows: T[];
  columns: Column<T>[];
  getRowId: (row: T) => string;
  onRowClick?: (row: T) => void;
  pageSize?: number;
  initialSort?: SortState;
  empty: ReactNode;
  remote?: RemoteControls;
}

export function DataTable<T>({
  caption,
  rows,
  columns,
  getRowId,
  onRowClick,
  pageSize = 8,
  initialSort,
  empty,
  remote,
}: DataTableProps<T>) {
  const [localSort, setLocalSort] = useState<SortState | null>(initialSort ?? null);
  const [localPage, setLocalPage] = useState(0);

  const sort = remote ? remote.sort : localSort;
  const sortColumn = sort ? columns.find((column) => column.key === sort.key) : undefined;
  const sorted = (() => {
    if (remote || !sort || !sortColumn?.sortValue) return rows;
    const getValue = sortColumn.sortValue;
    const factor = sort.direction === "asc" ? 1 : -1;
    return [...rows].sort((a, b) => {
      const left = getValue(a);
      const right = getValue(b);
      if (typeof left === "number" && typeof right === "number") return (left - right) * factor;
      return String(left).localeCompare(String(right), "fr") * factor;
    });
  })();

  const effectivePageSize = remote ? remote.pageSize : pageSize;
  const totalRows = remote ? remote.total : sorted.length;
  const pageCount = Math.max(1, Math.ceil(totalRows / effectivePageSize));
  const currentPage = remote ? Math.min(remote.page, pageCount) - 1 : Math.min(localPage, pageCount - 1);
  const visible = remote ? rows : sorted.slice(currentPage * pageSize, currentPage * pageSize + pageSize);
  const goToPage = (index: number) => (remote ? remote.onPageChange(index + 1) : setLocalPage(index));

  const toggleSort = (key: string) => {
    const next: SortState =
      sort?.key === key
        ? { key, direction: sort.direction === "asc" ? "desc" : "asc" }
        : { key, direction: "asc" };
    if (remote) {
      remote.onSortChange(next);
    } else {
      setLocalPage(0);
      setLocalSort(next);
    }
  };

  if (rows.length === 0) return <>{empty}</>;

  return (
    <div aria-busy={remote?.loading || undefined}>
      <div className={cn("overflow-x-auto transition-opacity", remote?.loading && "opacity-60")}>
        <table className="w-full min-w-[34rem] border-collapse text-left text-sm">
          <caption className="sr-only">{caption}</caption>
          <thead>
            <tr className="border-b border-line bg-canvas/70">
              {columns.map((column) => {
                const active = sort?.key === column.key;
                const SortIcon = !active ? ChevronsUpDown : sort?.direction === "asc" ? ArrowUp : ArrowDown;
                return (
                  <th
                    key={column.key}
                    scope="col"
                    aria-sort={active ? (sort?.direction === "asc" ? "ascending" : "descending") : undefined}
                    className={cn(
                      "px-4 py-2.5 text-[13px] font-semibold whitespace-nowrap text-muted",
                      column.align === "right" && "text-right",
                      column.hideOnMobile && "max-md:hidden",
                    )}
                  >
                    {column.sortValue ? (
                      <button
                        type="button"
                        onClick={() => toggleSort(column.key)}
                        className={cn(
                          "-mx-1.5 inline-flex items-center gap-1 rounded px-1.5 py-0.5 hover:bg-slate-soft hover:text-ink",
                          active && "text-ink",
                        )}
                      >
                        {column.header}
                        <SortIcon className={cn("size-3.5", !active && "opacity-50")} aria-hidden />
                      </button>
                    ) : (
                      column.header
                    )}
                  </th>
                );
              })}
            </tr>
          </thead>
          <tbody>
            {visible.map((row) => (
              <tr
                key={getRowId(row)}
                onClick={onRowClick ? () => onRowClick(row) : undefined}
                className={cn(
                  "border-b border-line last:border-b-0",
                  onRowClick && "cursor-pointer hover:bg-royal-50/50",
                )}
              >
                {columns.map((column) => (
                  <td
                    key={column.key}
                    className={cn(
                      "px-4 py-3 align-middle",
                      column.align === "right" && "text-right tabular-nums",
                      column.hideOnMobile && "max-md:hidden",
                    )}
                  >
                    {column.primary && onRowClick ? (
                      <button type="button" className="block max-w-full text-left">
                        {column.cell(row)}
                      </button>
                    ) : (
                      column.cell(row)
                    )}
                  </td>
                ))}
              </tr>
            ))}
          </tbody>
        </table>
      </div>

      {pageCount > 1 ? (
        <nav
          aria-label="Pagination"
          className="flex items-center justify-between gap-3 border-t border-line px-4 py-3 text-sm text-muted"
        >
          <p>
            {currentPage * effectivePageSize + 1}–{Math.min((currentPage + 1) * effectivePageSize, totalRows)} sur {totalRows}
          </p>
          <div className="flex items-center gap-1">
            <button
              type="button"
              onClick={() => goToPage(currentPage - 1)}
              disabled={currentPage === 0}
              className="inline-flex size-8 items-center justify-center rounded-md border border-line-strong bg-white hover:bg-canvas disabled:opacity-40"
              aria-label="Page précédente"
            >
              <ChevronLeft className="size-4" aria-hidden />
            </button>
            <span className="px-2 tabular-nums">
              {currentPage + 1} / {pageCount}
            </span>
            <button
              type="button"
              onClick={() => goToPage(currentPage + 1)}
              disabled={currentPage >= pageCount - 1}
              className="inline-flex size-8 items-center justify-center rounded-md border border-line-strong bg-white hover:bg-canvas disabled:opacity-40"
              aria-label="Page suivante"
            >
              <ChevronRight className="size-4" aria-hidden />
            </button>
          </div>
        </nav>
      ) : null}
    </div>
  );
}
