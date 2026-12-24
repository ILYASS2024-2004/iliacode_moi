"""Brique 3 - Decoupage naturel AST/Markdown (<= 450 tokens, overlap 50, SHA-256, ACL)."""

from __future__ import annotations

import ast
import hashlib
import json
import re
from pathlib import Path
from typing import Any

from shared.config import ACL_POLICY_PATH, CHUNK_MAX_TOKENS, CHUNK_OVERLAP_TOKENS, DEPOT_DIR

_TOKEN_WORD_RE = re.compile(r"\w+|[^\w\s]", re.UNICODE)
_TICKET_HEAD_RE = re.compile(r"^##\s+Ticket\s+TCK-", re.IGNORECASE)
_MD_HEAD_RE = re.compile(r"^(#{1,3})\s+(.+)$")


def compter_tokens(texte: str) -> int:
    """Compte le nombre de tokens approx (calibre sur Qwen BPE, rapide et deterministe)."""
    if not texte:
        return 0
    morceaux = _TOKEN_WORD_RE.findall(texte)
    # En BPE Qwen, les mots longs/arabes/snake_case valent ~1.15 sous-tokens en moyenne
    total = 0
    for m in morceaux:
        if len(m) <= 4:
            total += 1
        elif "_" in m:
            total += max(2, len(m.split("_")))
        else:
            total += max(1, (len(m) + 4) // 5)
    return total


def calculer_hash_fichier(chemin: Path) -> str:
    """Calcule l'empreinte SHA-256 d'un fichier pour la reindexation incrementale."""
    return hashlib.sha256(chemin.read_bytes()).hexdigest()


def charger_acl(acl_path: Path = ACL_POLICY_PATH) -> dict[str, Any]:
    """Charge brique3_rag/acl_policy.json."""
    return json.loads(acl_path.read_text(encoding="utf-8"))


def roles_pour_chemin(rel_path: str, acl: dict[str, Any]) -> list[str]:
    """Determine la liste stricte des roles autorises pour un chemin relatif du depot."""
    norm = rel_path.replace("\\", "/").lstrip("/")
    spec = acl.get("fichiers_specifiques", {})
    if norm in spec:
        return list(spec[norm])
    dossier = norm.split("/")[0] if "/" in norm else ""
    dossiers = acl.get("dossiers", {})
    if dossier in dossiers:
        return list(dossiers[dossier])
    return list(acl.get("defaut", ["admin"]))


def _decouper_lignes_fenetre(
    lignes: list[str],
    ligne_debut_base: int,
    max_tokens: int,
    overlap_tokens: int,
    prefixe: str = "",
) -> list[tuple[int, int, str]]:
    """Decoupe un bloc de lignes trop long en fenetres <= max_tokens avec recouvrement."""
    if not lignes:
        return []
    pref_toks = compter_tokens(prefixe) + (1 if prefixe else 0)
    budget = max(80, max_tokens - pref_toks)
    resultats: list[tuple[int, int, str]] = []
    idx = 0
    n = len(lignes)

    while idx < n:
        courant: list[str] = []
        toks = 0
        debut_i = idx
        while idx < n:
            l = lignes[idx]
            lt = max(1, compter_tokens(l))
            if courant and toks + lt > budget:
                break
            courant.append(l)
            toks += lt
            idx += 1

        corps = "\n".join(courant).strip()
        if corps:
            texte = f"{prefixe}\n{corps}".strip() if prefixe else corps
            resultats.append((ligne_debut_base + debut_i, ligne_debut_base + idx - 1, texte))

        if idx >= n:
            break

        # Recule de ~overlap_tokens lignes pour preserver la continuite intra-section
        if overlap_tokens > 0:
            recul_toks = 0
            new_idx = idx
            while new_idx > debut_i + 1 and recul_toks < overlap_tokens:
                new_idx -= 1
                recul_toks += max(1, compter_tokens(lignes[new_idx]))
            idx = new_idx
    return resultats


def _decouper_python(
    rel_path: str,
    contenu: str,
    max_tokens: int,
    overlap_tokens: int,
    est_test: bool,
) -> list[tuple[int, int, str]]:
    """Decoupe un fichier Python par AST (en-tete + fonctions/classes)."""
    lignes = contenu.splitlines()
    try:
        arbre = ast.parse(contenu)
    except SyntaxError:
        return _decouper_lignes_fenetre(lignes, 1, max_tokens, overlap_tokens)

    blocs: list[tuple[int, int, str]] = []
    premiers_defs = [
        n for n in arbre.body if isinstance(n, (ast.FunctionDef, ast.AsyncFunctionDef, ast.ClassDef))
    ]
    if not premiers_defs:
        return _decouper_lignes_fenetre(lignes, 1, max_tokens, overlap_tokens)

    # 1. En-tete (imports, constantes, docstring module)
    fin_entete = premiers_defs[0].lineno - 1
    if fin_entete >= 1:
        entete_lignes = lignes[:fin_entete]
        if any(l.strip() for l in entete_lignes):
            blocs.extend(_decouper_lignes_fenetre(entete_lignes, 1, max_tokens, 0))

    # 2. Fonctions / classes
    if est_test:
        # Regroupe les petits def test_* jusqu'a max_tokens sans couper une fonction
        groupe_lignes: list[str] = []
        g_debut = 0
        g_fin = 0
        g_toks = 0
        for node in premiers_defs:
            d, f = node.lineno, node.end_lineno or node.lineno
            seg_lignes = lignes[d - 1 : f]
            seg_txt = "\n".join(seg_lignes)
            seg_toks = compter_tokens(seg_txt)
            if groupe_lignes and g_toks + seg_toks > max_tokens:
                blocs.append((g_debut, g_fin, "\n".join(groupe_lignes)))
                groupe_lignes = []
                g_toks = 0
            if seg_toks > max_tokens:
                blocs.extend(_decouper_lignes_fenetre(seg_lignes, d, max_tokens, overlap_tokens))
            else:
                if not groupe_lignes:
                    g_debut = d
                groupe_lignes.extend(seg_lignes)
                g_fin = f
                g_toks += seg_toks
        if groupe_lignes:
            blocs.append((g_debut, g_fin, "\n".join(groupe_lignes)))
        return blocs

    for node in premiers_defs:
        d, f = node.lineno, node.end_lineno or node.lineno
        seg_lignes = lignes[d - 1 : f]
        seg_txt = "\n".join(seg_lignes)
        if compter_tokens(seg_txt) <= max_tokens:
            blocs.append((d, f, seg_txt))
        elif isinstance(node, ast.ClassDef):
            # Decoupe methode par methode pour les grandes classes
            sig = f"# Classe {node.name} ({rel_path})"
            methodes = [m for m in node.body if isinstance(m, (ast.FunctionDef, ast.AsyncFunctionDef))]
            if methodes:
                for m in methodes:
                    md, mf = m.lineno, m.end_lineno or m.lineno
                    mlignes = lignes[md - 1 : mf]
                    blocs.extend(_decouper_lignes_fenetre(mlignes, md, max_tokens, overlap_tokens, prefixe=sig))
            else:
                blocs.extend(_decouper_lignes_fenetre(seg_lignes, d, max_tokens, overlap_tokens, prefixe=sig))
        else:
            sig = seg_lignes[0].strip() if seg_lignes else ""
            blocs.extend(_decouper_lignes_fenetre(seg_lignes, d, max_tokens, overlap_tokens, prefixe=f"# {sig}"))
    return blocs


def _decouper_tickets_md(contenu: str, max_tokens: int, overlap_tokens: int) -> list[tuple[int, int, str]]:
    """Decoupe docs/historique_tickets.md strictement en '1 Ticket = 1 Chunk' (overlap 0 entre tickets)."""
    lignes = contenu.splitlines()
    sections: list[tuple[int, list[str]]] = []
    courant_debut = 1
    courant: list[str] = []

    for i, ligne in enumerate(lignes, start=1):
        if _TICKET_HEAD_RE.match(ligne) and courant:
            sections.append((courant_debut, courant))
            courant_debut = i
            courant = [ligne]
        else:
            if not courant:
                courant_debut = i
            courant.append(ligne)
    if courant:
        sections.append((courant_debut, courant))

    blocs: list[tuple[int, int, str]] = []
    for debut, seg_lignes in sections:
        texte = "\n".join(seg_lignes).strip()
        if not texte:
            continue
        if compter_tokens(texte) <= max_tokens:
            blocs.append((debut, debut + len(seg_lignes) - 1, texte))
        else:
            titre = seg_lignes[0].strip()
            blocs.extend(_decouper_lignes_fenetre(seg_lignes, debut, max_tokens, overlap_tokens, prefixe=titre))
    return blocs


def _decouper_markdown(contenu: str, max_tokens: int, overlap_tokens: int) -> list[tuple[int, int, str]]:
    """Decoupe un fichier Markdown par titres ## / ### avec fil d'Ariane et preservation d'en-tete de tableau."""
    lignes = contenu.splitlines()
    titre_h1 = ""
    titre_h2 = ""
    sections: list[tuple[int, str, list[str]]] = []
    cur_debut = 1
    cur_ariane = ""
    cur_lignes: list[str] = []

    for i, ligne in enumerate(lignes, start=1):
        m = _MD_HEAD_RE.match(ligne)
        if m:
            niveau = len(m.group(1))
            texte_titre = m.group(2).strip()
            if cur_lignes:
                sections.append((cur_debut, cur_ariane, cur_lignes))
            if niveau == 1:
                titre_h1 = texte_titre
                titre_h2 = ""
                cur_ariane = f"# {titre_h1}"
            elif niveau == 2:
                titre_h2 = texte_titre
                cur_ariane = f"{titre_h1} > {titre_h2}".strip(" >")
            else:
                cur_ariane = " > ".join(p for p in (titre_h1, titre_h2, texte_titre) if p)
            cur_debut = i
            cur_lignes = [ligne]
        else:
            cur_lignes.append(ligne)
    if cur_lignes:
        sections.append((cur_debut, cur_ariane, cur_lignes))

    blocs: list[tuple[int, int, str]] = []
    for debut, ariane, seg_lignes in sections:
        texte = "\n".join(seg_lignes).strip()
        if not texte:
            continue
        # Detecte en-tete de tableau Markdown si present dans la section
        table_header = ""
        for k in range(len(seg_lignes) - 1):
            if seg_lignes[k].strip().startswith("|") and set(seg_lignes[k + 1].replace("|", "").replace(":", "").replace("-", "").strip()) == set():
                if "-" in seg_lignes[k + 1]:
                    table_header = f"{seg_lignes[k]}\n{seg_lignes[k + 1]}"
                    break
        prefixe = f"[{ariane}]" if ariane else ""
        if compter_tokens(f"{prefixe}\n{texte}".strip()) <= max_tokens:
            blocs.append((debut, debut + len(seg_lignes) - 1, f"{prefixe}\n{texte}".strip()))
        else:
            pref_complet = f"{prefixe}\n{table_header}".strip() if table_header else prefixe
            blocs.extend(_decouper_lignes_fenetre(seg_lignes, debut, max_tokens, overlap_tokens, prefixe=pref_complet))
    return blocs


def decouper_fichier(
    chemin: Path,
    depot_dir: Path,
    acl: dict[str, Any],
    max_tokens: int = CHUNK_MAX_TOKENS,
    overlap_tokens: int = CHUNK_OVERLAP_TOKENS,
) -> list[dict[str, Any]]:
    """Decoupe un seul fichier du depot et retourne ses fiches normalisees."""
    rel = chemin.relative_to(depot_dir).as_posix()
    contenu = chemin.read_text(encoding="utf-8", errors="replace")
    file_hash = calculer_hash_fichier(chemin)
    acces = roles_pour_chemin(rel, acl)

    if chemin.suffix == ".py":
        est_test = rel.startswith("tests/") or chemin.name.startswith("test_")
        morceaux = _decouper_python(rel, contenu, max_tokens, overlap_tokens, est_test=est_test)
    elif chemin.name == "historique_tickets.md":
        morceaux = _decouper_tickets_md(contenu, max_tokens, overlap_tokens)
    elif chemin.suffix == ".md":
        morceaux = _decouper_markdown(contenu, max_tokens, overlap_tokens)
    else:
        morceaux = _decouper_lignes_fenetre(contenu.splitlines(), 1, max_tokens, overlap_tokens)

    fiches: list[dict[str, Any]] = []
    for idx, (l_deb, l_fin, texte) in enumerate(morceaux, start=1):
        chunk_id = f"{rel}::c{idx:03d}"
        fiches.append(
            {
                "id": chunk_id,
                "source": rel,
                "lignes": [int(l_deb), int(l_fin)],
                "acces": acces,
                "hash": file_hash,
                "nb_tokens": compter_tokens(texte),
                "texte": texte,
            }
        )
    return fiches


def decouper_depot(
    depot_dir: Path = DEPOT_DIR,
    acl_path: Path = ACL_POLICY_PATH,
    max_tokens: int = CHUNK_MAX_TOKENS,
    overlap_tokens: int = CHUNK_OVERLAP_TOKENS,
) -> list[dict[str, Any]]:
    """Parcourt tout le depot et retourne toutes les fiches chunks pretes pour l'indexation."""
    acl = charger_acl(acl_path)
    toutes_fiches: list[dict[str, Any]] = []
    for chemin in sorted(depot_dir.rglob("*")):
        if not chemin.is_file():
            continue
        if "__pycache__" in chemin.parts or chemin.name == "__init__.py":
            continue
        if chemin.suffix not in {".py", ".md", ".txt", ".json"}:
            continue
        toutes_fiches.extend(
            decouper_fichier(chemin, depot_dir, acl, max_tokens=max_tokens, overlap_tokens=overlap_tokens)
        )
    return toutes_fiches


def detecter_fichiers_modifies(
    depot_dir: Path = DEPOT_DIR,
    cache_hashes: dict[str, str] | None = None,
) -> tuple[list[Path], dict[str, str]]:
    """Compare les hashes SHA-256 actuels au cache pour la reindexation incrementale."""
    cache = cache_hashes or {}
    nouveaux_hashes: dict[str, str] = {}
    modifies: list[Path] = []
    for chemin in sorted(depot_dir.rglob("*")):
        if not chemin.is_file() or "__pycache__" in chemin.parts or chemin.name == "__init__.py":
            continue
        if chemin.suffix not in {".py", ".md", ".txt", ".json"}:
            continue
        rel = chemin.relative_to(depot_dir).as_posix()
        h = calculer_hash_fichier(chemin)
        nouveaux_hashes[rel] = h
        if cache.get(rel) != h:
            modifies.append(chemin)
    return modifies, nouveaux_hashes


if __name__ == "__main__":
    chunks = decouper_depot()
    max_t = max((c["nb_tokens"] for c in chunks), default=0)
    print(f"Total chunks generes : {len(chunks)} | Max tokens : {max_t}")
    par_fichier: dict[str, int] = {}
    for c in chunks:
        par_fichier[c["source"]] = par_fichier.get(c["source"], 0) + 1
    for src, cnt in sorted(par_fichier.items()):
        print(f"  {src:35} -> {cnt:4} chunks")
