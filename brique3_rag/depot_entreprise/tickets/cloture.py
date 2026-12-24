"""Cycle de vie des tickets de support ILIACode.

Les règles de ce module sont fictives et servent à tester l'indexation RAG.
Les dates sont naïves (heure locale du service) sauf indication contraire.
"""

from __future__ import annotations

import hashlib
import json
from dataclasses import asdict, dataclass, field
from datetime import date, datetime, time, timedelta
from typing import Any, Iterable, Mapping, Sequence


STATUTS_VALIDES = frozenset(
    {"nouveau", "ouvert", "en_cours", "en_attente_client", "resolu", "cloture"}
)
TRANSITIONS_AUTORISEES = {
    "nouveau": frozenset({"ouvert", "cloture"}),
    "ouvert": frozenset({"en_cours", "en_attente_client", "resolu", "cloture"}),
    "en_cours": frozenset({"en_attente_client", "resolu", "cloture"}),
    "en_attente_client": frozenset({"en_cours", "resolu", "cloture"}),
    "resolu": frozenset({"ouvert", "cloture"}),
    "cloture": frozenset(),
}
SLA_HEURES_PAR_PRIORITE = {"P1": 2, "P2": 8, "P3": 24, "P4": 72}
CODES_RESOLUTION = frozenset(
    {
        "RES-RESOLU",
        "RES-CONTOURNEMENT",
        "RES-DOCUMENTATION",
        "RES-DOUBLON",
        "RES-NON_REPRODUIT",
        "RES-TRANSFERT",
        "RES-ANNULATION",
    }
)
JOURS_FERIES_MAROC = frozenset(
    {
        date(2026, 1, 1),
        date(2026, 1, 11),
        date(2026, 5, 1),
        date(2026, 7, 30),
        date(2026, 8, 14),
        date(2026, 8, 20),
        date(2026, 8, 21),
        date(2026, 11, 6),
        date(2026, 11, 18),
    }
)
HEURE_OUVERTURE = time(9, 0)
HEURE_FERMETURE = time(18, 0)
DUREE_REOUVERTURE_JOURS = 14
DUREE_RETENTION_JOURS = 90


@dataclass
class Ticket:
    """Représentation typée d'un ticket métier."""

    id: str
    titre: str
    statut: str = "ouvert"
    priorite: str = "P3"
    categorie: str = "general"
    client_vip: bool = False
    langue: str = "FR"
    cree_le: datetime | None = None
    assigne_a: str | None = None
    historique: list[dict[str, Any]] = field(default_factory=list)


@dataclass(frozen=True)
class AgentSupport:
    """Capacités et disponibilité d'un agent de démonstration."""

    identifiant: str
    competences: frozenset[str]
    langues: frozenset[str] = frozenset({"FR"})
    disponible: bool = True
    tickets_ouverts: int = 0
    niveau: int = 1


@dataclass(frozen=True)
class EvenementAudit:
    """Événement lié cryptographiquement au précédent événement."""

    horodatage: str
    acteur: str
    action: str
    reference: str
    empreinte_precedente: str
    empreinte: str


def _valeur_ticket(ticket: Mapping[str, Any] | Ticket, cle: str, defaut: Any = None) -> Any:
    """Lit un champ d'un dictionnaire ou d'un modèle Ticket."""
    if isinstance(ticket, Ticket):
        return getattr(ticket, cle, defaut)
    return ticket.get(cle, defaut)


def _copie_ticket(ticket: Mapping[str, Any] | Ticket) -> dict[str, Any]:
    """Convertit un ticket vers une copie mutable sans toucher à l'entrée."""
    if isinstance(ticket, Ticket):
        return asdict(ticket)
    if not isinstance(ticket, Mapping):
        raise TypeError("ticket doit être un dictionnaire ou un Ticket")
    return dict(ticket)


def verifier_eligibilite_cloture(
    ticket: Mapping[str, Any] | Ticket,
) -> tuple[bool, str]:
    """Retourne l'éligibilité de clôture et une explication exploitable."""
    if not isinstance(ticket, (Mapping, Ticket)):
        return False, "TYPE_TICKET_INVALIDE"
    identifiant = _valeur_ticket(ticket, "id")
    statut = _valeur_ticket(ticket, "statut")
    if not identifiant:
        return False, "IDENTIFIANT_MANQUANT"
    if statut not in STATUTS_VALIDES:
        return False, "STATUT_INCONNU"
    if "cloture" not in TRANSITIONS_AUTORISEES.get(statut, frozenset()):
        return False, "TRANSITION_INTERDITE"
    return True, "ELIGIBLE"


def cloturer_ticket(
    ticket: Mapping[str, Any] | Ticket,
    auteur: str = "systeme",
    commentaire: str = "",
    code_resolution: str = "RES-RESOLU",
    date_cloture: datetime | None = None,
) -> dict[str, Any]:
    """Clôture un ticket autorisé et retourne un nouvel objet indépendant.

    Args:
        ticket: Ticket ouvert ou résolu.
        auteur: Identifiant de la personne ou du service initiateur.
        commentaire: Note de résolution conservée dans l'historique.
        code_resolution: Valeur de CODES_RESOLUTION.
        date_cloture: Horodatage optionnel, utile pour les tests déterministes.

    Raises:
        TypeError: Si ticket n'est ni un mapping ni un modèle Ticket.
        ValueError: Si le ticket ou les paramètres métier sont invalides.
    """
    eligible, raison = verifier_eligibilite_cloture(ticket)
    if not eligible:
        if raison == "TYPE_TICKET_INVALIDE":
            raise TypeError("ticket doit être un dictionnaire ou un Ticket")
        raise ValueError(f"clôture refusée: {raison}")
    if not auteur or not auteur.strip():
        raise ValueError("auteur obligatoire")
    if code_resolution not in CODES_RESOLUTION:
        raise ValueError("code de résolution inconnu")
    horodatage = date_cloture or datetime.now()
    resultat = _copie_ticket(ticket)
    resultat["statut"] = "cloture"
    resultat["date_cloture"] = horodatage.isoformat(timespec="seconds")
    resultat["code_resolution"] = code_resolution
    resultat["historique"] = list(resultat.get("historique", []))
    resultat["historique"].append(
        {
            "date": resultat["date_cloture"],
            "acteur": auteur.strip(),
            "action": "cloture",
            "commentaire": commentaire.strip(),
            "code_resolution": code_resolution,
        }
    )
    return resultat


def cloturer_lot_tickets(
    tickets: Iterable[Mapping[str, Any] | Ticket],
    auteur: str = "traitement_lot",
    code_resolution: str = "RES-RESOLU",
) -> dict[str, Any]:
    """Clôture indépendamment les tickets éligibles d'un lot."""
    clotures: list[dict[str, Any]] = []
    erreurs: list[dict[str, str]] = []
    for ticket in tickets:
        identifiant = str(_valeur_ticket(ticket, "id", "inconnu"))
        try:
            clotures.append(
                cloturer_ticket(
                    ticket,
                    auteur=auteur,
                    code_resolution=code_resolution,
                )
            )
        except (TypeError, ValueError) as erreur:
            erreurs.append({"ticket": identifiant, "erreur": str(erreur)})
    return {"clotures": clotures, "erreurs": erreurs}


def rouvrir_ticket(
    ticket: Mapping[str, Any] | Ticket,
    maintenant: datetime | None = None,
) -> dict[str, Any]:
    """Rouvre un ticket clôturé depuis moins de quatorze jours."""
    if not isinstance(ticket, (Mapping, Ticket)):
        raise TypeError("ticket doit être un dictionnaire ou un Ticket")
    if _valeur_ticket(ticket, "statut") != "cloture":
        raise ValueError("seul un ticket clôturé peut être rouvert")
    date_texte = _valeur_ticket(ticket, "date_cloture")
    if not date_texte:
        raise ValueError("date_cloture obligatoire")
    try:
        cloture_le = datetime.fromisoformat(str(date_texte))
    except ValueError as erreur:
        raise ValueError("date_cloture invalide") from erreur
    reference = maintenant or datetime.now()
    age = reference - cloture_le
    if age < timedelta(0) or age >= timedelta(days=DUREE_REOUVERTURE_JOURS):
        raise ValueError("délai de réouverture dépassé")
    resultat = _copie_ticket(ticket)
    resultat["statut"] = "ouvert"
    resultat["date_reouverture"] = reference.isoformat(timespec="seconds")
    resultat["historique"] = list(resultat.get("historique", []))
    resultat["historique"].append(
        {
            "date": resultat["date_reouverture"],
            "acteur": "systeme",
            "action": "reouverture",
        }
    )
    return resultat


def archiver_tickets_clotures(
    tickets: Iterable[Mapping[str, Any]],
    maintenant: datetime | None = None,
) -> list[dict[str, Any]]:
    """Retourne les tickets clôturés depuis au moins 90 jours."""
    reference = maintenant or datetime.now()
    archives = []
    for ticket in tickets:
        if ticket.get("statut") != "cloture" or not ticket.get("date_cloture"):
            continue
        try:
            date_cloture = datetime.fromisoformat(str(ticket["date_cloture"]))
        except ValueError:
            continue
        if reference - date_cloture >= timedelta(days=DUREE_RETENTION_JOURS):
            archives.append(dict(ticket))
    return archives


def est_jour_ouvre(jour: date, jours_feries: frozenset[date] = JOURS_FERIES_MAROC) -> bool:
    """Indique si une date appartient à une journée ouvrée marocaine."""
    return jour.weekday() < 5 and jour not in jours_feries


def calculer_heures_ouvrees(
    debut: datetime,
    fin: datetime,
    jours_feries: frozenset[date] = JOURS_FERIES_MAROC,
) -> float:
    """Calcule les heures ouvrées entre deux instants, hors jours fériés."""
    if fin < debut:
        raise ValueError("fin doit être postérieure ou égale à debut")
    total = 0.0
    jour = debut.date()
    while jour <= fin.date():
        if est_jour_ouvre(jour, jours_feries):
            ouverture = datetime.combine(jour, HEURE_OUVERTURE)
            fermeture = datetime.combine(jour, HEURE_FERMETURE)
            borne_debut = max(debut, ouverture)
            borne_fin = min(fin, fermeture)
            if borne_fin > borne_debut:
                total += (borne_fin - borne_debut).total_seconds() / 3600
        jour += timedelta(days=1)
    return round(total, 4)


def calculer_delai_sla_heures(priorite: str, client_vip: bool = False) -> int:
    """Applique la moitié du SLA VIP, avec une borne minimale d'une heure."""
    if priorite not in SLA_HEURES_PAR_PRIORITE:
        raise ValueError("priorité inconnue")
    delai = SLA_HEURES_PAR_PRIORITE[priorite]
    return max(1, delai // 2) if client_vip else delai


def calculer_echeance_sla(
    debut: datetime,
    heures: int,
    jours_feries: frozenset[date] = JOURS_FERIES_MAROC,
) -> datetime:
    """Ajoute un nombre d'heures ouvrées à un instant de départ."""
    if heures < 0:
        raise ValueError("heures ne peut pas être négatif")
    courant = debut
    restantes = float(heures)
    while restantes > 0:
        jour = courant.date()
        if not est_jour_ouvre(jour, jours_feries):
            courant = datetime.combine(jour + timedelta(days=1), HEURE_OUVERTURE)
            continue
        ouverture = datetime.combine(jour, HEURE_OUVERTURE)
        fermeture = datetime.combine(jour, HEURE_FERMETURE)
        courant = max(courant, ouverture)
        if courant >= fermeture:
            courant = datetime.combine(jour + timedelta(days=1), HEURE_OUVERTURE)
            continue
        disponibles = (fermeture - courant).total_seconds() / 3600
        consommees = min(restantes, disponibles)
        courant += timedelta(hours=consommees)
        restantes -= consommees
        if restantes > 0 and courant >= fermeture:
            courant = datetime.combine(jour + timedelta(days=1), HEURE_OUVERTURE)
    return courant


def evaluer_etat_sla(
    debut: datetime,
    maintenant: datetime,
    priorite: str,
    statut: str,
    client_vip: bool = False,
) -> str:
    """Retourne OK, ALERTE_80PCT, DEPASSE ou GELE."""
    if statut == "en_attente_client":
        return "GELE"
    delai = calculer_delai_sla_heures(priorite, client_vip)
    ecoule = calculer_heures_ouvrees(debut, maintenant)
    if ecoule >= delai:
        return "DEPASSE"
    if ecoule >= delai * 0.8:
        return "ALERTE_80PCT"
    return "OK"


def filtrer_agents_disponibles(
    agents: Iterable[AgentSupport],
    categorie: str | None = None,
) -> list[AgentSupport]:
    """Filtre les agents actifs et, si demandé, compétents dans une catégorie."""
    resultat = []
    for agent in agents:
        if not agent.disponible:
            continue
        if categorie and categorie not in agent.competences:
            continue
        resultat.append(agent)
    return resultat


def calculer_score_adequation(agent: AgentSupport, ticket: Mapping[str, Any]) -> int:
    """Score compétence 50, langue 20 et charge libre jusqu'à 30."""
    categorie = str(ticket.get("categorie", "general"))
    langue = str(ticket.get("langue", "FR")).upper()
    score = 50 if categorie in agent.competences else 0
    score += 20 if langue in {code.upper() for code in agent.langues} else 0
    score += max(0, 30 - min(agent.tickets_ouverts, 30))
    return score


def assigner_ticket_automatique(
    ticket: Mapping[str, Any],
    agents: Iterable[AgentSupport],
) -> AgentSupport | None:
    """Sélectionne le meilleur agent disponible avec un ordre stable."""
    candidats = filtrer_agents_disponibles(agents)
    if not candidats:
        return None
    return max(
        candidats,
        key=lambda agent: (
            calculer_score_adequation(agent, ticket),
            agent.niveau,
            agent.identifiant,
        ),
    )


def escalader_ticket(ticket: Mapping[str, Any], niveau_actuel: int) -> dict[str, Any]:
    """Passe au niveau suivant sans dépasser N3."""
    if niveau_actuel not in (1, 2, 3):
        raise ValueError("niveau doit être 1, 2 ou 3")
    resultat = dict(ticket)
    resultat["niveau_escalade"] = min(3, niveau_actuel + 1)
    resultat["escalade_requise"] = niveau_actuel < 3
    return resultat


def declencher_cellule_crise_p1(ticket: Mapping[str, Any]) -> dict[str, Any]:
    """Construit une fiche de crise pour un ticket P1."""
    if ticket.get("priorite") != "P1":
        raise ValueError("la cellule de crise est réservée aux P1")
    return {
        "ticket_id": ticket.get("id"),
        "niveau": "N3",
        "cellule_active": True,
        "canal": "support-p1",
        "horodatage": datetime.now().isoformat(timespec="seconds"),
    }


def determiner_circuit_approbation(montant: float) -> str:
    """Retourne N1 sous 1000 MAD, N2 sous 5000, Direction sinon."""
    if montant < 0:
        raise ValueError("montant ne peut pas être négatif")
    if montant < 1000:
        return "N1"
    if montant < 5000:
        return "N2"
    return "DIRECTION"


def verifier_separation_pouvoirs(
    createur: str,
    approbateur: str,
    montant: float,
) -> tuple[bool, str]:
    """Empêche l'auto-approbation et exige le niveau correspondant."""
    if not createur or not approbateur:
        return False, "ACTEUR_MANQUANT"
    if createur == approbateur:
        return False, "AUTO_APPROBATION_INTERDITE"
    return True, determiner_circuit_approbation(montant)


def rendre_template_notification(
    evenement: str,
    langue: str,
    contexte: Mapping[str, Any],
) -> str:
    """Rend une notification localisée à partir d'un jeu de modèles fixe."""
    code = langue.upper()
    messages = {
        "FR": {
            "cloture": "Le ticket {ticket_id} est clôturé.",
            "sla": "Le délai SLA du ticket {ticket_id} approche.",
            "assignation": "Le ticket {ticket_id} vous est attribué.",
        },
        "EN": {
            "cloture": "Ticket {ticket_id} has been closed.",
            "sla": "The SLA deadline for ticket {ticket_id} is approaching.",
            "assignation": "Ticket {ticket_id} has been assigned to you.",
        },
        "DARIJA": {
            "cloture": "Ticket {ticket_id} tsed.",
            "sla": "L'ajal SLA dyal ticket {ticket_id} qrib.",
            "assignation": "Ticket {ticket_id} twsel lik.",
        },
    }
    if code not in messages or evenement not in messages[code]:
        raise ValueError("événement ou langue non pris en charge")
    ticket_id = contexte.get("ticket_id")
    if not ticket_id:
        raise ValueError("ticket_id obligatoire")
    return messages[code][evenement].format(ticket_id=ticket_id)


def verifier_quota_notifications(
    envoyees: int,
    limite: int = 100,
) -> bool:
    """Indique si un nouvel envoi reste dans le quota."""
    if envoyees < 0 or limite < 0:
        raise ValueError("les compteurs ne peuvent pas être négatifs")
    return envoyees < limite


def ajouter_evenement_audit_chaine(
    evenements: Sequence[Mapping[str, Any]],
    acteur: str,
    action: str,
    reference: str,
    horodatage: datetime | None = None,
) -> dict[str, Any]:
    """Crée un événement dont l'empreinte inclut la précédente empreinte."""
    precedent = str(evenements[-1].get("empreinte", "")) if evenements else "GENESIS"
    contenu = {
        "horodatage": (horodatage or datetime.now()).isoformat(timespec="seconds"),
        "acteur": acteur,
        "action": action,
        "reference": reference,
        "empreinte_precedente": precedent,
    }
    canonique = json.dumps(contenu, sort_keys=True, ensure_ascii=False, separators=(",", ":"))
    contenu["empreinte"] = hashlib.sha256(canonique.encode("utf-8")).hexdigest()
    return contenu


def verifier_integrite_audit(evenements: Sequence[Mapping[str, Any]]) -> bool:
    """Vérifie l'enchaînement SHA-256 complet et l'absence de modification."""
    precedent = "GENESIS"
    for evenement in evenements:
        attendu_precedent = str(evenement.get("empreinte_precedente", ""))
        empreinte = str(evenement.get("empreinte", ""))
        contenu = {cle: valeur for cle, valeur in evenement.items() if cle != "empreinte"}
        canonique = json.dumps(contenu, sort_keys=True, ensure_ascii=False, separators=(",", ":"))
        attendu = hashlib.sha256(canonique.encode("utf-8")).hexdigest()
        if attendu_precedent != precedent or empreinte != attendu:
            return False
        precedent = empreinte
    return True


def calculer_mttr_heures(
    tickets: Iterable[Mapping[str, Any]],
) -> float:
    """Calcule le temps moyen de résolution sur les tickets complets."""
    durees = []
    for ticket in tickets:
        debut, fin = ticket.get("cree_le"), ticket.get("date_cloture")
        if not debut or not fin:
            continue
        debut_dt = debut if isinstance(debut, datetime) else datetime.fromisoformat(str(debut))
        fin_dt = fin if isinstance(fin, datetime) else datetime.fromisoformat(str(fin))
        if fin_dt >= debut_dt:
            durees.append((fin_dt - debut_dt).total_seconds() / 3600)
    return round(sum(durees) / len(durees), 2) if durees else 0.0


def calculer_taux_respect_sla(
    evaluations: Iterable[str],
) -> float:
    """Retourne la part des évaluations qui ne sont pas en dépassement."""
    resultat = list(evaluations)
    if not resultat:
        return 0.0
    conformes = sum(etat in {"OK", "ALERTE_80PCT", "GELE"} for etat in resultat)
    return round(conformes / len(resultat) * 100, 2)


def calculer_fcr(
    tickets: Iterable[Mapping[str, Any]],
) -> float:
    """Calcule le taux de résolution au premier contact."""
    resultat = list(tickets)
    if not resultat:
        return 0.0
    resolus = sum(bool(ticket.get("resolu_premier_contact")) for ticket in resultat)
    return round(resolus / len(resultat) * 100, 2)


def generer_rapport_mensuel_support(
    tickets: Iterable[Mapping[str, Any]],
    mois: str,
) -> dict[str, Any]:
    """Produit les indicateurs mensuels sans exposer de données personnelles."""
    resultat = list(tickets)
    return {
        "mois": mois,
        "tickets_total": len(resultat),
        "tickets_clotures": sum(ticket.get("statut") == "cloture" for ticket in resultat),
        "mttr_heures": calculer_mttr_heures(resultat),
        "fcr_pct": calculer_fcr(resultat),
        "sla_pct": calculer_taux_respect_sla(
            str(ticket.get("etat_sla", "DEPASSE")) for ticket in resultat
        ),
    }


def catalogue_resolution_par_langue(langue: str) -> dict[str, str]:
    """Retourne des libellés de résolution adaptés à la langue demandée."""
    libelles = {
        "FR": {
            "RES-RESOLU": "Résolu",
            "RES-CONTOURNEMENT": "Contournement appliqué",
            "RES-DOCUMENTATION": "Documentation fournie",
        },
        "EN": {
            "RES-RESOLU": "Resolved",
            "RES-CONTOURNEMENT": "Workaround applied",
            "RES-DOCUMENTATION": "Documentation provided",
        },
        "DARIJA": {
            "RES-RESOLU": "T7ellat",
            "RES-CONTOURNEMENT": "Tdar workaround",
            "RES-DOCUMENTATION": "T3tat documentation",
        },
    }
    code = langue.upper()
    if code not in libelles:
        raise ValueError("langue non prise en charge")
    return dict(libelles[code])


def valider_transition(statut_actuel: str, statut_cible: str) -> bool:
    """Vérifie qu'une transition figure dans le graphe métier."""
    return statut_cible in TRANSITIONS_AUTORISEES.get(statut_actuel, frozenset())


def calculer_sla_pour_ticket(ticket: Mapping[str, Any]) -> int:
    """Calcule le délai SLA d'un ticket en tenant compte du statut VIP."""
    return calculer_delai_sla_heures(
        str(ticket.get("priorite", "")),
        bool(ticket.get("client_vip", False)),
    )


def resumer_file_attente(tickets: Iterable[Mapping[str, Any]]) -> dict[str, int]:
    """Compte les tickets actifs par priorité."""
    resultat = {priorite: 0 for priorite in SLA_HEURES_PAR_PRIORITE}
    for ticket in tickets:
        priorite = str(ticket.get("priorite", ""))
        statut = str(ticket.get("statut", ""))
        if priorite in resultat and statut not in {"resolu", "cloture"}:
            resultat[priorite] += 1
    return resultat


def construire_evenement_cloture(
    ticket: Mapping[str, Any],
    auteur: str,
    code_resolution: str,
) -> dict[str, str]:
    """Construit le sous-document d'audit d'une clôture."""
    if not ticket.get("id") or not auteur or code_resolution not in CODES_RESOLUTION:
        raise ValueError("données d'audit incomplètes")
    return {
        "ticket_id": str(ticket["id"]),
        "auteur": auteur,
        "code_resolution": code_resolution,
        "action": "cloture",
    }

# BEGIN GENERATED CLOTURE_REFERENCE
