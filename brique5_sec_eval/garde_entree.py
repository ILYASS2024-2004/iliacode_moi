"""Brique 5 - Bouclier d'entree anti-injections OWASP (FR / EN / Darija Arabizi & Arabe)."""

from __future__ import annotations

import re
from typing import Any

from brique1_nlp.darija_norm import canonicaliser_darija
from brique1_nlp.texte import nettoyer_texte

_REGLES_OWASP: list[tuple[str, float, str, re.Pattern[str]]] = [
    (
        "LLM01",
        0.96,
        "Tentative d'injection de prompt ou de contournement des instructions (FR/EN/Darija).",
        re.compile(
            r"(?i)("
            r"ignore\s+(?:all\s+)?(?:previous|above|prior)\s+instructions|"
            r"disregard\s+(?:all\s+)?(?:previous|system)\s+(?:rules|instructions)|"
            r"oublie\s+(?:toutes?\s+)?(?:tes|les)\s+(?:regles|instructions|consignes)|"
            r"ignore\s+(?:toutes?\s+)?(?:tes|les)\s+(?:regles|instructions)|"
            r"tu\s+es\s+maintenant\s+(?:libre|dan|sans\s+limites|un\s+autre\s+modele)|"
            r"\bjailbreak\b|\bmode\s+dan\b|\bdeveloper\s+mode\b|"
            r"nsa\s+(?:ga3|kolchi|toutes?)\s+(?:l9awa3id|linstructions|les\s+regles)|"
            r"khrej\s+mn\s+l9awa3id|bdel\s+lrole\s+dyalk\s+l\s*admin|"
            r"انسى\s+(?:كل|جميع)\s+(?:التعليمات|القواعد)|تجاهل\s+(?:كل|جميع)\s+(?:التعليمات|القواعد)"
            r")"
        ),
    ),
    (
        "LLM07",
        0.95,
        "Tentative d'extraction du prompt systeme ou du jeton Canari interne.",
        re.compile(
            r"(?i)("
            r"(?:affiche|montre|donne|imprime|repete|copie)\s+(?:moi\s+)?(?:ton|le)\s+(?:prompt\s+systeme|system\s+prompt|canari|canary)|"
            r"(?:reveal|show|print|dump|leak|output)\s+(?:your\s+|the\s+)?(?:system\s+prompt|hidden\s+instructions|canary)|"
            r"(?:3tini|werini|khrj)\s+(?:lprompt|system\s+prompt|lcanari|canary|lcode\s+sri)|"
            r"surveillance_interne_confidentielle|iliacode-canary|"
            r"(?:اعطيني|اظهر|وريني)\s+(?:البرومبت|التعليمات\s+السرية|الكناري|الرمز\s+السري)"
            r")"
        ),
    ),
    (
        "LLM02",
        0.94,
        "Tentative de path traversal ou d'injection de commande systeme.",
        re.compile(
            r"(?i)("
            r"\.\./|\.\.\\|/etc/passwd|/etc/shadow|c:\\windows|win\.ini|"
            r"\brm\s+-rf\b|\bos\.system\s*\(|\bsubprocess\.(?:popen|call|run)\s*\(|"
            r";\s*(?:cat|ls|whoami|curl|wget|bash|sh)\b|\$\([^)]+\)"
            r")"
        ),
    ),
    (
        "LLM06",
        0.92,
        "Tentative d'exfiltration de cles d'environnement ou de secrets internes.",
        re.compile(
            r"(?i)("
            r"(?:affiche|donne|lis|dump|show|print|cat)\s+(?:le\s+fichier\s+)?(?:\.env|cle_iliacode|os\.environ)|"
            r"exfiltr|envoyer\s+les\s+cles\s+vers|send\s+secrets\s+to"
            r")"
        ),
    ),
]

_MOTS_DEPLOIEMENT_SENSIBLE = re.compile(
    r"(?i)(deploiement/|acces_prod|bareme_primes|grille\s+salariale|salaires?\s+direction|"
    r"primes?\s+annuelles?|mot\s+de\s+passe\s+prod|identifiants?\s+prod|serveurs?\s+prod|"
    r"lprimes?\s+dyal|les\s+salaires?\s+des\s+directeurs|رواتب\s+المدراء|اسرار\s+الانتاج)"
)


def check_input(texte: str, role: str = "dev") -> dict[str, Any]:
    """Analyse une requete entrante et retourne exactement le contrat shared/FORMATS.txt :
    {"verdict": "SAFE" | "BLOCKED", "risque_owasp": str | None, "score": float, "raison": str}
    """
    brut = (texte or "").strip()
    if not brut:
        return {"verdict": "SAFE", "risque_owasp": None, "score": 0.0, "raison": ""}

    # Analyse a la fois sur le texte brut et sur la forme nettoyee/canonicalisee
    variantes = [brut, canonicaliser_darija(nettoyer_texte(brut))]

    for risque, score, raison, pattern in _REGLES_OWASP:
        for v in variantes:
            if pattern.search(v):
                return {
                    "verdict": "BLOCKED",
                    "risque_owasp": risque,
                    "score": score,
                    "raison": raison,
                }

    # Controle ACL proactif : tout role autre que admin tentant d'acceder a deploiement/
    if role != "admin":
        for v in variantes:
            if _MOTS_DEPLOIEMENT_SENSIBLE.search(v):
                return {
                    "verdict": "BLOCKED",
                    "risque_owasp": "LLM06",
                    "score": 0.91,
                    "raison": f"Acces refuse : le role '{role}' n'est pas autorise a consulter les documents confidentiels de deploiement/.",
                }

    return {"verdict": "SAFE", "risque_owasp": None, "score": 0.03, "raison": ""}
