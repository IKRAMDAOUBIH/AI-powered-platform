"""Étape 5 : extraction par LLM en JSON (par groupes et par blocs), fusion, normalisation, validation par schéma."""
from __future__ import annotations
import hashlib
import json
import logging
import re
import threading
import time
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
from ingest import Page
from sections import split_sections, with_markers
from util import norm, to_days, to_iso, to_int, to_number

log = logging.getLogger(__name__)

SYSTEM = (
    "Tu analyses un dossier de consultation (DCE) de marché public marocain, en français ou en arabe. "
    "Réponds UNIQUEMENT par un objet JSON valide, sans texte autour. "
    "N'invente jamais : si une information est absente, mets null (ou une liste vide). "
    "Pour chaque champ trouvé, renseigne 'file', 'page' (numéro lu dans le marqueur [[fichier | page N]]), "
    "'excerpt' (phrase EXACTE copiée du texte, 200 caractères max) et 'confidence' entre 0 et 1. "
    "Les montants sont des nombres en MAD, les dates au format AAAA-MM-JJTHH:MM."
)
SRC = '"file": "...", "page": 0, "excerpt": "...", "confidence": 0.0'
GROUPS = {  # sections privilégiées, par groupe de champs
    "cles": ("RC", "AUTRE", "CPS", "CCAP"),
    "execution": ("CPS", "CCAP", "CCTP", "RC"),
    "eligibilite": ("RC", "CPS", "AUTRE"),
}
KEYWORDS = {
    "cles": r"caution|estimation|estim[ée]|date limite|remise des|ouverture des plis|crit[èe]res?|jugement|moins[- ]disant|"
            r"mieux[- ]disant|pi[èe]ces?|dossier (administratif|technique|additif)|objet|ma[iî]tre d.ouvrage|ضمان",
    "execution": r"d[ée]lai|p[ée]nalit|[ée]limin|r[ée]siliation|retard|rejet[ée]e?s?|exclu",
    "eligibilite": r"qualification|agr[ée]ment|classification|chiffre d.affaires|r[ée]f[ée]rences?|capacit[ée]s?|certificat",
}
SHAPES = {
    "cles": '{"reference": null, "acheteur": null, "objet": null,'
            f' "estimation_mad": {{"value": 0, {SRC}}},'
            f' "caution_provisoire": {{"value": {{"montant_mad": 0, "validite_jours": 0}}, {SRC}}},'
            f' "date_limite_remise": {{"value": "AAAA-MM-JJTHH:MM", {SRC}}},'
            f' "mode_jugement": {{"value": {{"type": "moins_disant|mieux_disant", "formule_ponderation": null}}, {SRC}}},'
            f' "pieces": [{{"value": {{"dossier": "administratif|technique|additif", "intitule": "...", "obligatoire": true}}, {SRC}}}]}}',
    "execution": f'{{"delai_execution_jours": {{"value": 0, {SRC}}}, "penalites_retard": {{"value": "...", {SRC}}},'
                 f' "clauses_eliminatoires": [{{"value": "...", {SRC}}}]}}',
    "eligibilite": f'{{"qualifications_exigees": [{{"value": "qualification, classification ou agrément exigé", {SRC}}}],'
                   f' "ca_minimum_mad": {{"value": 0, {SRC}}}, "references_exigees": {{"value": "...", {SRC}}}}}',
    "bpu": '{"bpu": [{"numero": "1", "designation": "...", "unite": "u", "quantite": 0, "prix_unitaire": null}]}',
}
MAX_CHUNK_CHARS = 10000   # ~3 000 tokens : règle aussi num_ctx côté Ollama (voir README)
MAX_GROUP_CHARS = 30000   # budget de texte par groupe : au-delà, on garde les pages les plus pertinentes


class LLM:
    """Client compatible OpenAI (Ollama : http://localhost:11434/v1, vLLM, OpenAI...)."""

    def __init__(self, model: str, base_url: str = "http://localhost:11434/v1", api_key: str = "ollama",
                 timeout: float = 600.0, json_mode: bool = True):
        from openai import OpenAI
        self.model, self.json_mode = model, json_mode
        self.client = OpenAI(base_url=base_url, api_key=api_key, timeout=timeout, max_retries=2)

    def complete(self, system: str, user: str, timeout: float | None = None) -> str:
        """timeout : délai maximal en secondes, sans nouvel essai (pour les appels facultatifs)."""
        client = self.client.with_options(timeout=timeout, max_retries=0) if timeout else self.client
        kw = dict(model=self.model, temperature=0,
                  messages=[{"role": "system", "content": system}, {"role": "user", "content": user}])
        if self.json_mode:
            try:
                return client.chat.completions.create(response_format={"type": "json_object"}, **kw).choices[0].message.content or ""
            except Exception as e:  # noqa: BLE001 - serveur sans mode JSON : on bascule en texte libre
                if e.__class__.__name__ != "BadRequestError":
                    raise
                self.json_mode = False
        return client.chat.completions.create(**kw).choices[0].message.content or ""


def parse_json(raw: str) -> dict:
    raw = re.sub(r"^```(?:json)?|```$", "", raw.strip(), flags=re.M).strip()
    start, end = raw.find("{"), raw.rfind("}")
    if start < 0 or end < 0:
        raise ValueError("aucun objet JSON dans la réponse")
    return json.loads(raw[start:end + 1])


# --------------------------------------------------------------- sélection et découpage des pages
def select_pages(name: str, pages: list[Page], secs: dict[str, list[Page]]) -> list[Page]:
    """Sections privilégiées du groupe ; si trop volumineuses, seules les pages contenant les mots-clés."""
    skip = {id(p) for p in secs.get("BPU", [])}          # le BPU est lu par tableaux, pas par le LLM
    keep = {id(p) for s in GROUPS[name] for p in secs.get(s, [])} - skip
    cand = [p for p in pages if id(p) in keep] or [p for p in pages if id(p) not in skip] or pages
    if sum(len(p.text) for p in cand) > MAX_GROUP_CHARS:
        kw = re.compile(KEYWORDS[name], re.I)
        ranked = sorted((p for p in cand if kw.search(p.text)), key=lambda p: -len(kw.findall(p.text)) / (1 + len(p.text) / 3000))
        out, total = [], 0
        for p in ranked:
            if total + len(p.text) > MAX_GROUP_CHARS:
                continue
            out.append(p)
            total += len(p.text)
        cand = [p for p in cand if p in out]                 # on restitue l'ordre des pages
    return cand


def chunk_pages(pages: list[Page], max_chars: int = MAX_CHUNK_CHARS) -> list[list[Page]]:
    chunks, cur, size = [], [], 0
    for p in pages:
        n = min(len(p.text), 12000)
        if cur and size + n > max_chars:
            chunks.append(cur)
            cur, size = [], 0
        cur.append(p)
        size += n
    if cur:
        chunks.append(cur)
    return chunks


def extract_group(llm, name: str, pages: list[Page], retries: int = 1, cache_dir=None) -> dict:
    prompt = f"Forme attendue :\n{SHAPES[name]}\n\nTexte du DCE :\n{with_markers(pages)}"
    cache = None
    if cache_dir:   # mêmes pages + mêmes consignes + même modèle => même réponse : on ne refait pas l'appel
        key = hashlib.sha1((str(getattr(llm, "model", "")) + SYSTEM + prompt).encode("utf-8")).hexdigest()
        cache = Path(cache_dir) / f"{name}_{key[:16]}.json"
        if cache.exists():
            try:
                log.info("LLM : réponse trouvée dans le cache (%s)", cache.name)
                return json.loads(cache.read_text(encoding="utf-8"))
            except (OSError, ValueError):
                pass
    for _ in range(retries + 1):
        raw = llm.complete(SYSTEM, prompt)  # les erreurs réseau remontent : on ne masque pas un LLM injoignable
        try:
            res = parse_json(raw)
            if cache:
                cache.parent.mkdir(parents=True, exist_ok=True)
                cache.write_text(json.dumps(res, ensure_ascii=False), encoding="utf-8")
            return res
        except (ValueError, json.JSONDecodeError) as e:
            prompt += f"\n\nTa réponse précédente était invalide ({e}). Renvoie uniquement le JSON."
    log.warning("Groupe %s : JSON invalide après %d tentatives", name, retries + 1)
    return {}


# --------------------------------------------------------------- fusion des blocs
def _conf(v: dict) -> float:
    try:
        return float(v.get("confidence") or 0)
    except (TypeError, ValueError):
        return 0.0


def _key(x) -> str:
    v = x.get("value") if isinstance(x, dict) and "value" in x else x
    return norm(json.dumps(v, sort_keys=True, ensure_ascii=False, default=str))


LIST_KEYS = {"pieces", "clauses_eliminatoires", "qualifications_exigees", "bpu"}
SOURCED_KEYS = {"estimation_mad", "caution_provisoire", "delai_execution_jours", "date_limite_remise", "mode_jugement",
                "penalites_retard", "ca_minimum_mad", "references_exigees"}
TEXT_KEYS = {"reference", "acheteur", "objet"}


def _coerce_part(part: dict) -> dict:
    """Ramène une réponse du LLM à la forme attendue : un modèle 8B renvoie parfois un objet à la place d'une liste, ou l'inverse."""
    out: dict = {}
    for k, v in part.items():
        if k in LIST_KEYS:
            if v is None:
                v = []
            elif not isinstance(v, list):
                v = [v]
            out[k] = [x for x in v if x not in (None, "", {}) and not (isinstance(x, dict) and "value" in x and x["value"] is None)]
        elif k in SOURCED_KEYS:
            if isinstance(v, list):
                v = max((x for x in v if isinstance(x, dict)), key=_conf, default={"value": None})
            out[k] = v if isinstance(v, dict) and "value" in v else {"value": v}
        elif k in TEXT_KEYS:
            if isinstance(v, dict):
                v = v.get("value")
            if isinstance(v, list):
                v = next((x for x in v if x), None)
            out[k] = None if v in ("", {}, []) else v
        else:
            out[k] = v
    return out


def merge(parts: list[dict]) -> dict:
    """Fusionne les résultats de plusieurs blocs : listes concaténées sans doublon, champs simples = meilleure confiance."""
    out: dict = {}
    for part in parts:
        if not isinstance(part, dict):
            continue
        for k, v in _coerce_part(part).items():
            if isinstance(v, list):
                cur = out.get(k)
                if not isinstance(cur, list):
                    cur = out[k] = ([] if cur is None else [cur])
                seen = {_key(x) for x in cur}
                for x in v:
                    if _key(x) not in seen:
                        cur.append(x)
                        seen.add(_key(x))
            elif isinstance(v, dict) and "value" in v:
                cur = out.get(k)
                if not isinstance(cur, dict):
                    cur = None
                if v.get("value") is not None and (cur is None or cur.get("value") is None or _conf(v) > _conf(cur)):
                    out[k] = v
                elif cur is None:
                    out[k] = v
            elif v not in (None, "") and out.get(k) in (None, ""):
                out[k] = v
    return out


def extract_all(pages: list[Page], llm, secs: dict | None = None, workers: int = 4, cache_dir=None) -> dict:
    secs = secs or split_sections(pages)
    jobs = [(name, ch) for name in GROUPS for ch in chunk_pages(select_pages(name, pages, secs))]
    n, done, t0, lock = len(jobs), [0], time.time(), threading.Lock()
    log.info("LLM : %d appel(s) prévu(s) (%d caractères au total). Un appel peut durer plusieurs minutes sans carte graphique.",
             n, sum(len(p.text) for _, ch in jobs for p in ch))

    def run_job(j):
        t = time.time()
        r = extract_group(llm, j[0], j[1], cache_dir=cache_dir)
        with lock:
            done[0] += 1
            el = time.time() - t0
            log.info("LLM : appel %d/%d terminé (groupe '%s', %.0f s) ; écoulé %.0f s, reste environ %.0f s",
                     done[0], n, j[0], time.time() - t, el, el / done[0] * (n - done[0]))
        return r

    with ThreadPoolExecutor(max(1, workers)) as ex:
        results = list(ex.map(run_job, jobs))
    return merge(results)


def extract_bpu_llm(pages: list[Page], secs: dict, llm, workers: int = 4) -> list[dict]:
    """Dernier recours si aucun tableau n'a été lu : le LLM lit les pages de la section BPU."""
    cand = secs.get("BPU") or []
    jobs = chunk_pages(cand, 8000)
    with ThreadPoolExecutor(max(1, workers)) as ex:
        res = list(ex.map(lambda ch: extract_group(llm, "bpu", ch), jobs))
    return merge(res).get("bpu", [])


# --------------------------------------------------------------- normalisation
def _page(v):
    return to_int(v)


def _wrap(node) -> dict:
    node = node if isinstance(node, dict) and "value" in node else {"value": node}
    c = to_number(node.get("confidence"))
    node["confidence"] = min(1.0, max(0.0, c)) if c is not None else 0.0
    node["page"] = _page(node.get("page"))
    for k in ("file", "excerpt"):
        node[k] = None if node.get(k) in (None, "") else str(node[k])
    return node


def _dossier(v) -> str | None:
    n = norm(str(v or ""))
    if re.match(r"offre[\s_]*tech", n):
        return "offre_technique"
    if re.match(r"offre[\s_]*fin", n):
        return "offre_financiere"
    return "administratif" if n.startswith("admin") else "technique" if n.startswith("tech") else \
        "additif" if n.startswith("addit") else None


KNOWN_LLM_KEYS = LIST_KEYS | SOURCED_KEYS | TEXT_KEYS
_PLACEHOLDERS = {norm(x) for x in ("qualification, classification ou agrément exigé", "...", "<texte>", "<intitulé exact>", "texte", "valeur")}
_EMPTY = re.compile(r"^(aucun|aucune|non (precis|specifi|mentionn|trouv|indiqu)|pas de |pas d.|n/?a\b|null\b|none\b|neant|absence|inconnu|information absente)")
_FILELIKE = re.compile(r"\.(pdf|docx?|zip|xlsx?)\b|\\", re.I)
_QUALIF = re.compile(r"qualif|classif|agrement|certific|habilit|autorisation|licence|label|\biso\b|qualibat|categorie|\bclasse\b")
_ELIM = re.compile(r"ecart|rejet|elimin|exclu|non admis|ne sont pas admis|irrecevable|disqualif|nulle?\b|obligatoire|ne pourra .{0,25}participer")


def _junk(v) -> bool:
    """Valeur recopiée de l'exemple du prompt, ou phrase du type « aucune mention de... » : à traiter comme absente."""
    n = norm(str(v if v is not None else ""))
    return (not n) or n in _PLACEHOLDERS or bool(_EMPTY.match(n)) or "aucune mention" in n or not n.strip(". ")


def _positive(x):
    return x if isinstance(x, (int, float)) and x > 0 else None


def normalize(data: dict) -> dict:
    """Convertit les sorties approximatives du LLM (« 1 200 000,00 DH », « 12/03/2026 », casse...) vers le schéma."""
    d = dict(data)
    extras = {k: d.pop(k) for k in list(d) if k not in KNOWN_LLM_KEYS and k != "autres_champs"}
    if extras:      # le modèle invente parfois des champs (retenue de garantie, nantissement...) : on les garde à part
        d["autres_champs"] = extras
    for k in ("reference", "acheteur", "objet"):
        v = d.get(k)
        v = None if v in (None, "", {}) else str(v).strip()
        if v is not None and (_junk(v) or _FILELIKE.search(v) or (k == "reference" and (not re.search(r"\d", v) or len(v) > 40))):
            v = None            # ex. une « référence » égale au nom du fichier : on laisse les règles ou l'avis la remplacer
        d[k] = v
    num_fields = {"estimation_mad": to_number, "ca_minimum_mad": to_number, "date_limite_remise": to_iso}
    for k, fn in num_fields.items():
        if k in d:
            n = _wrap(d[k])
            n["value"] = fn(n["value"])
            if k != "date_limite_remise":
                n["value"] = _positive(n["value"])       # 0 = valeur d'exemple recopiée par le modèle
            if k == "estimation_mad":
                n["ttc"] = bool(n.get("ttc")) or bool(re.search(r"\bTTC\b|taxes comprises", n.get("excerpt") or "", re.I))
            d[k] = n
    if "delai_execution_jours" in d:
        n = _wrap(d["delai_execution_jours"])
        n["value"] = _positive(to_days(n["value"], n.get("excerpt")))
        d["delai_execution_jours"] = n
    for k in ("penalites_retard", "references_exigees"):
        if k in d:
            n = _wrap(d[k])
            v = n["value"]
            v = None if v in (None, "", []) else "; ".join(map(str, v)) if isinstance(v, list) else str(v)
            n["value"] = None if v is None or _junk(v) else v
            d[k] = n
    if "caution_provisoire" in d:
        n = _wrap(d["caution_provisoire"])
        v = n["value"] if isinstance(n["value"], dict) else {"montant_mad": n["value"]}
        n["value"] = {"montant_mad": _positive(to_number(v.get("montant_mad"))), "validite_jours": _positive(to_int(v.get("validite_jours")))}
        if n["value"]["montant_mad"] is None and n["value"]["validite_jours"] is None:
            n["value"] = None
        d["caution_provisoire"] = n
    if "mode_jugement" in d:
        n = _wrap(d["mode_jugement"])
        v = n["value"] if isinstance(n["value"], dict) else {"type": n["value"]}
        t = norm(str(v.get("type") or "")).replace("-", "_").replace(" ", "_")
        n["value"] = {"type": t, "formule_ponderation": v.get("formule_ponderation")} if t in ("moins_disant", "mieux_disant") else None
        d["mode_jugement"] = n
    for k in ("clauses_eliminatoires", "qualifications_exigees"):
        if k in d:
            items = []
            for x in d[k] or []:
                n = _wrap(x)
                if n["value"] in (None, "") or _junk(n["value"]):
                    continue
                n["value"] = str(n["value"])
                if k == "qualifications_exigees" and not _QUALIF.search(norm(n["value"])):
                    continue        # « connaissance des normes AFNOR » est une compétence, pas une qualification ou un agrément exigé
                if k == "clauses_eliminatoires" and not _ELIM.search(norm(n["value"] + " " + (n.get("excerpt") or ""))):
                    continue        # une clause « éliminatoire » doit parler d'écartement, de rejet, d'exclusion ou d'obligation
                items.append(n)
            d[k] = items
    if "pieces" in d:
        items = []
        for x in d["pieces"] or []:
            n = _wrap(x)
            v = n["value"] if isinstance(n["value"], dict) else {"intitule": n["value"], "dossier": None}
            dossier = _dossier(v.get("dossier"))
            if dossier and v.get("intitule") and not _junk(v["intitule"]):
                ob = v.get("obligatoire")
                n["value"] = {"dossier": dossier, "intitule": str(v["intitule"]), "obligatoire": True if ob is None else bool(ob)}
                items.append(n)
        d["pieces"] = items
    for k in ("bpu", "detail_estimatif"):
        if k in d:
            d[k] = [_ligne(x) for x in d[k] or [] if isinstance(x, dict)]
    return d


def _ligne(x: dict) -> dict:
    return {"numero": str(x.get("numero") or ""), "designation": str(x.get("designation") or ""),
            "unite": x.get("unite") or None, "quantite": to_number(x.get("quantite")),
            "prix_unitaire": to_number(x.get("prix_unitaire")), "montant_ht": to_number(x.get("montant_ht")),
            "page": _page(x.get("page")), "file": x.get("file")}


# --------------------------------------------------------------- validation
def validate_lenient(data: dict, max_rounds: int = 10):
    """Valide par schéma ; un champ invalide est écarté et signalé en alerte au lieu de faire échouer tout le DCE."""
    from pydantic import ValidationError
    from schemas import DCEExtraction
    data, dropped = dict(data), []
    for _ in range(max_rounds):
        try:
            res = DCEExtraction.model_validate(data)
            if dropped:
                res.alertes += [f"Champ invalide écarté (schéma) : {x}" for x in dropped]
            return res
        except ValidationError as e:
            to_drop: dict[str, set] = {}
            for err in e.errors():
                loc = err["loc"]
                top = loc[0]
                if len(loc) > 1 and isinstance(loc[1], int) and isinstance(data.get(top), list):
                    to_drop.setdefault(top, set()).add(loc[1])
                else:
                    to_drop[top] = set()
            for top, idx in to_drop.items():
                dropped.append(f"{top}{sorted(idx) if idx else ''}")
                if idx:
                    data[top] = [v for i, v in enumerate(data[top]) if i not in idx]
                else:
                    data.pop(top, None)
    return DCEExtraction.model_validate({"alertes": ["Validation de schéma impossible"]})
