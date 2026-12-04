"""Extraction par règles (sans LLM) : filet de sécurité pour les champs clés et mode --no-llm."""
from __future__ import annotations
import re
from ingest import Page
from util import norm, to_iso, to_number
from checks import fr_to_int

AMOUNT = re.compile(r"(\d[\d\s\u00a0.,]*\d|\d)\s*(?:dh|dhs|mad|dirhams?)\b", re.I)
REF = re.compile(r"appel\s+d.offres?\s+ouvert\s*(?:sur\s+offres?\s+de\s+prix\s*)?n\s*[°ºo]?\s*(\d{1,4}\s*/\s*\d{4}(?:/\w+)*)", re.I)
DATE_TRIGGER = re.compile(r"remise des (plis|offres)|date limite|depot des (plis|offres)|ouverture des plis|seance publique"
                          r"|offres? de prix n.?\s*\d+\s*/\s*\d{4} du")
CLAUSE = re.compile(r"(sera|seront|est|sont)\s+(ecart|rejet|elimin)|offre non conforme|visite des lieux est obligatoire")


_HEAD = re.compile(r"^\W*(?:[IVX]+\s*[.)\-]\s*)?dossier\s+(administratif|technique|offre\s+technique|offre\s+financi[eè]re)\b", re.I)
_NUM = re.compile(r"^(\d{1,2})\s*[.)]\s+(\S.*)")
_ALPHA = re.compile(r"^([a-z])\s*\)\s+(\S.*)")
_BULLET = re.compile(r"^(?:[\ue000-\uf8ff•▪·\-–]|9|x)\s+(\S.*)")
_ROMAN = re.compile(r"^([IVX]{1,4})\s*[.)]\s+([A-ZÉÈ].*)")
_FIN_OK = re.compile(r"^(l.acte d.engagement|le bordereau|le d[ée]tail estimatif|la d[ée]composition)", re.I)
# Condition explicite seulement. « le cas échéant » ne rend facultatif que les attestations/autorisations (le récépissé de caution
# ou la note des moyens restent exigés) : en cas de doute on garde « obligatoire », pour que la check-list du module E reste prudente.
_COND = re.compile(r"lorsque le concurrent|s.il s.agit|si le concurrent|non install|lorsqu.il|autorisations?\b.*le cas echeant")
_AWARD = re.compile(r"^pour le concurrent auquel il est envisag", re.I)


_ALONE = re.compile(r"^(?:\d{1,2}|[a-zA-Z]|[IVX]{1,4})\s*[.)]$")


def _logical_lines(text: str):
    """Recolle un numéro isolé (« 1. », « I. », « a) ») avec la ligne suivante : certains PDF les placent dans des blocs séparés."""
    pending = ""
    for raw in text.splitlines():
        line = raw.strip()
        if not line:
            continue
        if _ALONE.match(line):
            pending = line
            continue
        yield (pending + " " + line).strip() if pending else line
        pending = ""


def find_pieces(pages: list[Page]) -> list[dict]:
    """Pièces exigées lues dans la structure normalisée du RC (art. 28 à 31 du décret) : dossier administratif, technique,
    offre technique, offre financière. Déterministe : plus fiable qu'un petit LLM pour une liste aussi réglementée."""
    items: list[dict] = []
    cur, cont, award = None, None, False
    for p in pages:
        for line in _logical_lines(p.text):
            m = _HEAD.match(line)
            if m and len(line) <= 70:
                key = norm(m.group(1))
                cur = "administratif" if key == "administratif" else "technique" if key == "technique" else \
                    "offre_technique" if "technique" in key else "offre_financiere"
                cont, award = None, False
                continue
            if cur is None:
                continue
            if _AWARD.match(line):                        # les pièces qui suivent ne sont exigées que de l'attributaire pressenti
                award, cont = True, None
                continue
            if re.match(r"^ARTICLE\s+\d+", line, re.I):          # fin de l'article « contenu du dossier »
                return _finish_pieces(items)
            text = None
            if cur == "administratif":
                mm = _NUM.match(line)
                text = mm.group(2) if mm else None
            elif cur == "technique":
                mm = _ALPHA.match(line) or _BULLET.match(line)
                text = mm.groups()[-1] if mm else None
            elif cur == "offre_technique":
                mm = _ROMAN.match(line)
                text = mm.group(2) if mm else None
            else:
                mm = _BULLET.match(line)
                text = mm.group(1) if mm and _FIN_OK.match(mm.group(1)) else None
            if text:
                cont = {"dossier": cur, "text": text, "file": p.file, "page": p.page, "excerpt": line[:200],
                        "quand": "attributaire" if award else "depot"}
                items.append(cont)
            elif cont is not None and (line[0].islower() or line[0] in "(«'’") and not re.search(r"[;:]|\.\s", cont["text"]):
                cont["text"] += " " + line
            else:
                cont = None
    return _finish_pieces(items)


def _finish_pieces(items: list[dict]) -> list[dict]:
    out, seen = [], set()
    for it in items:
        full = it["text"]
        short = re.split(r"\s*[;:]\s|\.\s|\s*[;:.]$", full)[0].strip(" .,;:")
        short = (short[:137] + "…") if len(short) > 140 else short
        key = (it["dossier"], norm(short))
        if len(short) < 4 or key in seen:
            continue
        seen.add(key)
        out.append({"value": {"dossier": it["dossier"], "intitule": short[0].upper() + short[1:],
                              "obligatoire": not _COND.search(norm(full)), "quand": it["quand"]},
                    "file": it["file"], "page": it["page"], "excerpt": it["excerpt"], "confidence": 0.6})
    return out if len(out) >= 4 else []


def _sentences(text: str):
    return [s.strip() for s in re.split(r"(?<=[.;])\s+", re.sub(r"\s*\n\s*", " ", text)) if s.strip()]


def _src(p: Page, s: str, conf: float = 0.5) -> dict:
    return {"file": p.file, "page": p.page, "excerpt": s.strip()[:200], "confidence": conf}


def find_rules(pages: list[Page]) -> dict:
    out: dict = {}
    clauses: list = []
    for p in pages:
        for s in _sentences(p.text):
            n = norm(s)
            amt = AMOUNT.search(s)
            kw = re.search(r"caution(?:nement)? provisoire", s, re.I)
            c_amt = AMOUNT.search(s, kw.end()) if kw else None
            e_kw = re.search(r"estimation|montant estimatif|co[uû]t estimatif", s, re.I)
            e_amt = AMOUNT.search(s, e_kw.end()) if e_kw else None
            if "reference" not in out and (m := REF.search(s)):
                out["reference"] = re.sub(r"\s+", "", m.group(1))
            if "acheteur" not in out and (m := re.search(r"(?i:ma[iî]tre d.ouvrage du march[ée][^.]{0,120}?\best)\s+([A-ZÀ-Ý][A-ZÀ-Ý'’ \-]{4,100})", s)):
                out["acheteur"] = m.group(1).strip()
            if "objet" not in out and (m := re.search(r"(?:a|ayant)\s+pour\s+objet\s+(.+)", s, re.I)):
                out["objet"] = re.sub(r"\s*[;:]\s*x?\s*$", "", m.group(1)).strip()[:250]
            if "caution_provisoire" not in out and c_amt:
                v = re.search(r"(\d+)\s*(?:jours|j)\b", n) if "validit" in n else None
                out["caution_provisoire"] = {"value": {"montant_mad": to_number(c_amt.group(1)),
                                                       "validite_jours": int(v.group(1)) if v else None}, **_src(p, s)}
            if "estimation_mad" not in out and e_amt and not re.search(r"caution", s[e_kw.start():e_amt.start()], re.I):
                out["estimation_mad"] = {"value": to_number(e_amt.group(1)), "ttc": bool(re.search(r"\bTTC\b|taxes comprises", s, re.I)),
                                         **_src(p, s)}
            if "delai_execution_jours" not in out and (t := re.search(r"delai\s+(?:global|d.\s*execution)", n)):
                m = re.search(r"\(?(\d+)\)?\s*(?:[a-z\-\s()]{0,40}?)\b(jours?|mois|semaines?)\b", n[t.end():])
                if m:
                    mult = {"jour": 1, "mois": 30, "semaine": 7}[m.group(2).rstrip("s") if m.group(2) != "mois" else "mois"]
                    out["delai_execution_jours"] = {"value": int(m.group(1)) * mult, **_src(p, s)}
            if "date_limite_remise" not in out and DATE_TRIGGER.search(n):
                iso = to_iso(s)
                if iso:
                    out["date_limite_remise"] = {"value": iso, **_src(p, s)}
            if "penalites_retard" not in out and re.search(r"p[ée]nalit[ée]", s, re.I) and re.search(r"par jour", n) \
                    and (rate := re.search(r"(\w+)\s+pour\s+mille", n)):
                r = fr_to_int(rate.group(1)) if not rate.group(1).isdigit() else int(rate.group(1))
                cap = re.search(r"plafonn\w*\s+a\s+(\d+(?:[.,]\d+)?)\s*%", norm(p.text))
                val = (f"{r} pour mille" if r else "pénalité") + " par jour calendaire de retard" \
                      + (f", plafonnée à {float(cap.group(1).replace(',', '.')):g} % du montant du marché" if cap else "")
                out["penalites_retard"] = {"value": val, **_src(p, s)}
            if "mode_jugement" not in out and (m := re.search(r"offre (?:la )?(mieux|moins)[- ]disante?", n)):
                out["mode_jugement"] = {"value": {"type": m.group(1) + "_disant", "formule_ponderation": None}, **_src(p, s)}
            if len(clauses) < 8 and CLAUSE.search(n):
                clauses.append({"value": s[:300], **_src(p, s, 0.5)})
    if clauses:
        out["clauses_eliminatoires"] = clauses
    pieces = find_pieces(pages)
    if pieces:
        out["pieces"] = pieces
    return out


def fill_missing(data: dict, pages: list[Page], rule_data: dict | None = None) -> dict:
    """Complète les champs absents ou vides (le LLM garde la priorité) ; les clauses des règles s'ajoutent à celles du LLM."""
    for k, v in (rule_data if rule_data is not None else find_rules(pages)).items():
        cur = data.get(k)
        if k == "pieces":                 # la liste réglementaire lue dans le RC remplace celle du LLM
            data[k] = v
            data["_rules_pieces"] = True
        elif k == "clauses_eliminatoires" and isinstance(cur, list) and cur:
            seen = {norm(str((c.get("value") if isinstance(c, dict) else c) or ""))[:50] for c in cur}
            cur += [c for c in v if norm(c["value"])[:50] not in seen]
        elif not cur or (isinstance(cur, dict) and cur.get("value") is None):
            data[k] = v
    return data


SOURCED_RULE_KEYS = ("estimation_mad", "caution_provisoire", "delai_execution_jours", "date_limite_remise", "mode_jugement")


def prefer_verified_rules(data: dict, rule_data: dict) -> list[str]:
    """Si la valeur du LLM n'a pas pu être vérifiée dans sa page mais que les règles ont trouvé une valeur citée mot pour mot,
    on garde celle des règles. -> liste des champs remplacés."""
    swapped = []
    for k in SOURCED_RULE_KEYS:
        cur, r = data.get(k), rule_data.get(k)
        if r and isinstance(cur, dict) and cur.get("value") is not None and cur.get("verified") is False:
            data[k] = {**r, "verified": True}
            swapped.append(k)
    cur, r = data.get("penalites_retard"), rule_data.get("penalites_retard")   # une valeur chiffrée vaut mieux qu'une paraphrase
    if r and isinstance(cur, dict) and cur.get("value") and not re.search(r"\d", str(cur["value"])):
        data["penalites_retard"] = {**r, "verified": True}
        swapped.append("penalites_retard")
    return swapped
