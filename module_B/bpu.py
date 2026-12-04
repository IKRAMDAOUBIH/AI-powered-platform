"""Étape 7 du module B : extraction du BPU et du détail estimatif (tableaux d'abord, texte ensuite).

Tout est produit sous forme de dictionnaires compatibles avec schemas.LigneBPU.
"""
from __future__ import annotations
import re
from decimal import Decimal, ROUND_HALF_UP
from ingest import Page
from util import norm, to_number

UNITS = {"u", "m", "ml", "m2", "m3", "kg", "t", "l", "ens", "fft", "ff", "forfait", "h", "j", "jour", "mois",
         "pce", "piece", "unite", "nb", "km", "lot", "qt", "kw", "ha", "m.l", "mn", "ft"}
_NUMERO = {"n", "no", "num", "numero", "art", "article", "ordre", "n prix", "prix n", "rubrique", "poste", "rang"}


def _role(cell: str) -> str | None:
    raw = cell or ""
    if re.search(r"[\u0600-\u06FF]", raw):  # en-têtes arabes
        if "الوحدوي" in raw or "سعر الوحدة" in raw or "ثمن الوحدة" in raw:
            return "prix_unitaire"
        if any(w in raw for w in ("المبلغ", "المجموع", "الإجمالي", "الاجمالي")):
            return "montant"
        if "الكمية" in raw:
            return "quantite"
        if "الوحدة" in raw:
            return "unite"
        if any(w in raw for w in ("البيان", "التعيين")):
            return "designation"
        if "رقم" in raw:
            return "numero"
        return None
    n = re.sub(r"[^\w\s]", " ", norm(raw))
    n = re.sub(r"\s+", " ", n).strip()
    if not n or "lettre" in n:
        return None
    if "unitaire" in n or re.match(r"^p ?u\b", n):
        return "prix_unitaire"
    if "montant" in n or "prix total" in n or n.startswith("total"):
        return "montant"
    if n.startswith("quant") or n in {"qte", "qt"}:
        return "quantite"
    if n in {"unite", "unites", "u", "un"}:
        return "unite"
    if any(w in n for w in ("designation", "libelle", "nature", "description", "prestation", "ouvrage")):
        return "designation"
    if n in _NUMERO or n.startswith("numero"):
        return "numero"
    return None


def _header_map(row: list[str]) -> dict | None:
    roles: dict = {}
    for j, c in enumerate(row):
        r = _role(c)
        if r and r not in roles:
            roles[r] = j
    if "designation" in roles and ({"prix_unitaire", "quantite", "montant"} & roles.keys()):
        roles["_w"] = len(row)
        return roles
    return None


_LABEL = re.compile(r"(?:L['’]\s*(?:ensemble|unit[eé]|article)|Le\s+(?:m[eé]tre\s+(?:lin[eé]aire|carr[eé]|cube)|forfait|kilo(?:gramme)?|litre|jour|mois)"
                    r"|La\s+(?:pi[eè]ce|s[eé]rie|tonne)|Les?\s+\d+\s*m[eè]tres?)\s*:?\s*(?P<tail>[^:]*)$", re.I)


def _split_label(des: str):
    """'Collecteur L'unité: U 14,00' -> ('Collecteur', False, 'U', 14.0) ; 'L'unité:' seul -> ('', True, None, None)."""
    d = re.sub(r"\s+", " ", des or "").strip()
    m = _LABEL.search(d)
    if not m:
        return d, False, None, None
    rest = d[:m.start()].strip()
    unit = qty = None
    for tok in m.group("tail").split():
        if unit is None and qty is None and norm(tok).rstrip(".") in UNITS:
            unit = tok
        elif qty is None and re.fullmatch(r"\d[\d.,]*", tok):
            qty = to_number(tok)
    return rest, rest == "", unit, qty


def _money(x) -> float | None:
    return None if x is None else float(Decimal(str(x)).quantize(Decimal("0.01"), ROUND_HALF_UP))


def _parse_table(rows: list[list[str]], prev_map: dict | None):
    """-> (lignes, totaux, carte_colonnes, a_une_colonne_quantite)"""
    cmap, start = None, 0
    for i, row in enumerate(rows[:4]):
        cmap = _header_map(row)
        if cmap:
            start = i + 1
            break
    if not cmap:  # tableau sans en-tête : suite du tableau précédent s'il a la même largeur
        if prev_map and rows and len(rows[0]) == prev_map["_w"]:
            cmap = prev_map
        else:
            return [], {}, None, False
    lines, totals, section, head = [], {}, None, cmap.get("_head")   # le parent peut venir de la page précédente
    for row in rows[start:]:
        row = [(c or "") for c in row] + [""] * (cmap["_w"] - len(row))
        get = lambda k: row[cmap[k]].strip() if k in cmap else ""  # noqa: E731
        des, num, unite = get("designation"), get("numero"), get("unite")
        q, pu, mt = to_number(get("quantite")), to_number(get("prix_unitaire")), to_number(get("montant"))
        joined = norm(" ".join(row))
        if "sous total" in joined or "sous-total" in joined:
            continue
        if re.search(r"\b(total|tva|ttc)\b", joined) and q is None and not unite:
            val = next((v for v in (to_number(c) for c in reversed(row)) if v is not None), None)
            if val is not None:
                key = "total_ttc" if "ttc" in joined else "tva" if "tva" in joined else "total_ht"
                totals.setdefault(key, val)
            continue
        des, only_label, t_unit, t_q = _split_label(des)
        unite = unite or (t_unit or "")
        q = q if q is not None else t_q
        if not des and not num and q is not None and lines and lines[-1]["quantite"] is None and not only_label:
            lines[-1]["quantite"] = q                       # quantité tombée sur la rangée suivante
            lines[-1]["unite"] = lines[-1]["unite"] or unite or None
            if lines[-1]["prix_unitaire"] is not None:
                lines[-1]["montant_ht"] = _money(q * lines[-1]["prix_unitaire"])
            continue
        if only_label and not num and head and (q is not None or unite):   # désignation et quantité sur deux rangées
            num, des = head
        if not des and not num:
            continue
        if q is None and pu is None and mt is None and not unite:  # titre de lot / rubrique
            section = des or num
            if re.fullmatch(r"\d+(?:\.\d+)*", num) and des:
                head = (num, des)
            continue
        if head and num.startswith(head[0] + ".") and (len(des) < 14 or re.match(r"(?i)(Ø|DN\b|d[ée]bit|diam|P\.?F|\d)", des)):
            des = f"{head[1]} - {des}"   # « Ø200 » seul n'a aucun sens : on rattache le poste à son parent
        if q is not None and pu is not None and mt is None:
            mt = _money(q * pu)
        lines.append({"numero": num or str(len(lines) + 1), "designation": des or (section or ""),
                      "unite": unite or None, "quantite": q, "prix_unitaire": pu, "montant_ht": mt})
    cmap["_head"] = head
    return lines, totals, cmap, "quantite" in cmap


def _num_tok(t: str) -> bool:
    return bool(re.fullmatch(r"\d[\d.,]*", t))


def lines_from_text(pages: list[Page]) -> list[dict]:
    """Repli pour les scans : lignes « 1.2  Béton armé  m3  25  1250,00  31250,00 ». Heuristique, à relire."""
    out = []
    for p in pages:
        for raw in p.text.splitlines():
            tok = raw.split()
            if len(tok) < 4 or not re.fullmatch(r"\d+(?:[.\-]\d+)*[.)]?", tok[0]):
                continue
            nums = []
            while tok and _num_tok(tok[-1]) and len(nums) < 3:
                nums.insert(0, tok.pop())
            if not nums or len(tok) < 2:
                continue
            unite = tok[-1] if norm(tok[-1]).rstrip(".") in UNITS else None
            if unite is None and len(nums) < 2:
                continue
            designation = " ".join(tok[1:-1] if unite else tok[1:])
            if not designation:
                continue
            q = pu = mt = None
            if len(nums) >= 2:
                q, pu = to_number(nums[0]), to_number(nums[1])
                mt = to_number(nums[2]) if len(nums) == 3 else _money(q * pu) if q is not None and pu is not None else None
            else:
                pu = to_number(nums[0])
            out.append({"numero": tok[0].rstrip(".)"), "designation": designation, "unite": unite,
                        "quantite": q, "prix_unitaire": pu, "montant_ht": mt, "page": p.page, "file": p.file})
    return out


def _dedupe(lines: list[dict]) -> list[dict]:
    seen, out = set(), []
    for l in lines:
        k = (l["numero"], norm(l["designation"]))
        if k not in seen:
            seen.add(k)
            out.append(l)
    return out


def split_bpu_de(lines: list[dict], qty_table_flags: list[bool] | None = None) -> tuple[list[dict], list[dict]]:
    """BPU : numéro, désignation, unité, prix unitaire. Détail estimatif : lignes avec quantité."""
    bpu = [{**l, "quantite": None, "montant_ht": None} for l in lines]
    de = [l for l, f in zip(lines, qty_table_flags or [l.get("quantite") is not None] * len(lines)) if f]
    return _dedupe(bpu), _dedupe(de)


def quality_alerts(lines: list[dict]) -> list[str]:
    """Détecte une lecture de tableau dégradée (numéros déformés, espaces perdus) : les quantités sont alors suspectes."""
    if not lines:
        return []
    bad_num = [l["numero"] for l in lines if not re.fullmatch(r"[A-Za-z]{0,3}\d+(?:[.\-]\d+)*[a-z]?", l["numero"])]
    no_space = [l for l in lines if len(l["designation"]) > 25 and " " not in l["designation"]]
    if len(bad_num) > 0.1 * len(lines) or len(no_space) > 0.1 * len(lines):
        return [f"Lecture du BPU dégradée : {len(bad_num)} numéro(s) illisible(s) (ex. « {bad_num[0] if bad_num else ''} ») et "
                f"{len(no_space)} désignation(s) sans espaces sur {len(lines)} lignes. Les quantités sont NON FIABLES "
                "(une virgule décimale peut être perdue). Installer pdfplumber (pip install pdfplumber) puis relancer."]
    return []


def extract_bpu(pages: list[Page], secs: dict[str, list[Page]]) -> dict:
    """-> {"bpu": [...], "detail_estimatif": [...], "totaux_doc": {...}, "methode": "tableaux|texte|aucune"}"""
    def from_tables(cands: list[Page]):
        lines, flags, totals, prev = [], [], {}, None
        for p in cands:
            for rows in p.tables:
                got, tot, cmap, has_q = _parse_table(rows, prev)
                prev = cmap or prev
                for l in got:
                    lines.append({**l, "page": p.page, "file": p.file})
                    flags.append(has_q)
                for k, v in tot.items():
                    totals.setdefault(k, v)
        return lines, flags, totals

    for cands in (secs.get("BPU") or [], pages):  # d'abord les pages de la section BPU, puis tout le DCE
        lines, flags, totals = from_tables(cands)
        if lines:
            bpu, de = split_bpu_de(lines, flags)
            return {"bpu": bpu, "detail_estimatif": de, "totaux_doc": totals, "methode": "tableaux", "alertes": quality_alerts(de or bpu)}
    lines = lines_from_text(secs.get("BPU") or pages)
    if lines:
        bpu, de = split_bpu_de(lines)
        return {"bpu": bpu, "detail_estimatif": de, "totaux_doc": {}, "methode": "texte", "alertes": []}
    return {"bpu": [], "detail_estimatif": [], "totaux_doc": {}, "methode": "aucune", "alertes": []}


def compute_totaux(de: list[dict], tva_taux: float = 0.20, doc_totals: dict | None = None) -> tuple[dict | None, list[str]]:
    """Total HT/TVA/TTC recalculé depuis les lignes ; contrôle contre les totaux du document s'ils existent."""
    alerts = []
    amounts = [Decimal(str(l["montant_ht"] if l.get("montant_ht") is not None else l["quantite"] * l["prix_unitaire"]))
               for l in de if l.get("montant_ht") is not None or (l.get("quantite") is not None and l.get("prix_unitaire") is not None)]
    doc_totals = doc_totals or {}
    if not amounts:
        if doc_totals.get("total_ht") is not None:
            ht = doc_totals["total_ht"]
            return {"total_ht": ht, "tva_taux": tva_taux, "tva": doc_totals.get("tva"),
                    "total_ttc": doc_totals.get("total_ttc"), "origine": "document"}, alerts
        return None, alerts
    ht = sum(amounts).quantize(Decimal("0.01"), ROUND_HALF_UP)
    tva = (ht * Decimal(str(tva_taux))).quantize(Decimal("0.01"), ROUND_HALF_UP)
    res = {"total_ht": float(ht), "tva_taux": tva_taux, "tva": float(tva), "total_ttc": float(ht + tva), "origine": "calcule"}
    dht = doc_totals.get("total_ht")
    if dht is not None and abs(dht - float(ht)) > max(1.0, 0.005 * abs(dht)):
        alerts.append(f"Total HT du document ({dht:,.2f}) ≠ somme des lignes ({float(ht):,.2f}) : tableau mal lu ou erreur du DCE.")
    return res, alerts
