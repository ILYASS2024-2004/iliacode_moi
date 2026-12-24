"""Validateurs de saisie du portail de tickets ILIACode."""

from __future__ import annotations

import csv
import html
import io
import re
import unicodedata
from datetime import date, datetime
from typing import Any, Iterable, Mapping, Sequence


FILIALES_AUTORISEES = frozenset(
    {"FES", "RABAT", "CASABLANCA", "TANGER", "MARRAKECH", "AGADIR", "MEKNES", "OUJDA"}
)
LANGUES_AUTORISEES = frozenset({"FR", "EN", "DARIJA"})
PRIORITES_AUTORISEES = frozenset({"p1", "p2", "p3", "p4"})
EXTENSIONS_AUTORISEES = frozenset({".pdf", ".png", ".jpg", ".jpeg", ".txt", ".csv"})
TAILLE_MAX_PIECE_KO = 10_240
CHAMPS_PAYLOAD = frozenset(
    {"titre", "description", "priorite", "filiale", "langue", "telephone", "client"}
)
MOTS_SPAM = frozenset({"gagner maintenant", "offre garantie", "cliquez ici"})


def _texte_normalise(valeur: str) -> str:
    """Normalise les espaces Unicode sans supprimer les accents."""
    return " ".join(unicodedata.normalize("NFC", valeur).split())


def valider_titre_ticket(titre: Any, longueur_max: int = 120) -> bool:
    """Vérifie qu'un titre est lisible, non vide et de longueur raisonnable."""
    if not isinstance(titre, str):
        return False
    valeur = _texte_normalise(titre)
    if not valeur or len(valeur) > longueur_max:
        return False
    return any(caractere.isalnum() for caractere in valeur)


def normaliser_reference_ticket(reference: Any) -> str | None:
    """Retourne une référence canonique TCK-00042 ou None si elle est invalide."""
    if not isinstance(reference, (str, int)):
        return None
    valeur = str(reference).strip().upper()
    valeur = re.sub(r"^(?:TCK|TICKET)[\s_-]*", "", valeur)
    if not valeur.isdigit() or not 1 <= int(valeur) <= 999_999:
        return None
    return f"TCK-{int(valeur):05d}"


def valider_piece_jointe(piece: Any) -> bool:
    """Applique une liste blanche d'extensions et une limite de taille."""
    if not isinstance(piece, Mapping):
        return False
    nom = piece.get("nom")
    taille = piece.get("taille_ko")
    if not isinstance(nom, str) or not nom.strip() or not isinstance(taille, (int, float)):
        return False
    if isinstance(taille, bool) or taille <= 0 or taille > TAILLE_MAX_PIECE_KO:
        return False
    nom_fichier = nom.strip().lower()
    suffixes = re.findall(r"\.[a-z0-9]+", nom_fichier)
    if len(suffixes) > 1:
        return False
    return bool(suffixes and suffixes[-1] in EXTENSIONS_AUTORISEES)


def valider_tags(tags: Any, maximum: int = 8) -> bool:
    """Vérifie une liste de tags uniques et de longueur limitée."""
    if not isinstance(tags, (list, tuple, set)) or len(tags) > maximum:
        return False
    if any(not isinstance(tag, str) for tag in tags):
        return False
    valeurs = [_texte_normalise(tag).casefold() for tag in tags]
    return all(1 <= len(tag) <= 32 for tag in valeurs) and len(set(valeurs)) == len(valeurs)


def valider_filiale(filiale: Any) -> bool:
    """Vérifie le code d'une filiale connue."""
    return isinstance(filiale, str) and filiale.strip().upper() in FILIALES_AUTORISEES


def valider_code_langue(langue: Any) -> bool:
    """Accepte les codes FR, EN et DARIJA sans tenir compte de la casse."""
    return isinstance(langue, str) and langue.strip().upper() in LANGUES_AUTORISEES


def valider_telephone_maroc(telephone: Any) -> bool:
    """Accepte les formats nationaux et internationaux marocains usuels."""
    if not isinstance(telephone, str):
        return False
    chiffres = re.sub(r"[\s().-]", "", telephone)
    if chiffres.startswith("+212"):
        chiffres = "0" + chiffres[4:]
    elif chiffres.startswith("00212"):
        chiffres = "0" + chiffres[5:]
    return bool(re.fullmatch(r"0[5-7]\d{8}", chiffres))


def valider_numero_client(numero: Any) -> bool:
    """Vérifie l'identifiant client canonique CLI suivi de six chiffres."""
    return isinstance(numero, str) and bool(re.fullmatch(r"CLI-\d{6}", numero.strip().upper()))


def nettoyer_description_ticket(description: Any, longueur_max: int = 8_000) -> str:
    """Nettoie une description sans interpréter son contenu comme du HTML."""
    if not isinstance(description, str):
        raise TypeError("description doit être une chaîne")
    valeur = unicodedata.normalize("NFC", description)
    valeur = "".join(
        caractere for caractere in valeur if caractere in "\n\t" or ord(caractere) >= 32
    )
    valeur = _texte_normalise(valeur)
    if len(valeur) > longueur_max:
        valeur = valeur[:longueur_max]
    return html.escape(valeur, quote=True)


def valider_import_lot_csv(contenu: Any) -> dict[str, Any]:
    """Valide les colonnes minimales d'un CSV et retourne les lignes sans lever."""
    if not isinstance(contenu, str) or not contenu.strip():
        return {"ok": False, "lignes": [], "erreurs": ["CSV vide ou invalide"]}
    try:
        lecteur = csv.DictReader(io.StringIO(contenu))
        champs = set(lecteur.fieldnames or [])
        requis = {"titre", "description", "priorite", "filiale"}
        if not requis.issubset(champs):
            return {
                "ok": False,
                "lignes": [],
                "erreurs": [f"colonnes manquantes: {', '.join(sorted(requis - champs))}"],
            }
        lignes = list(lecteur)
    except csv.Error as erreur:
        return {"ok": False, "lignes": [], "erreurs": [str(erreur)]}
    erreurs = []
    for numero, ligne in enumerate(lignes, start=2):
        if not valider_titre_ticket(ligne.get("titre")):
            erreurs.append(f"ligne {numero}: titre invalide")
        if not valider_filiale(ligne.get("filiale")):
            erreurs.append(f"ligne {numero}: filiale invalide")
    return {"ok": not erreurs, "lignes": lignes if not erreurs else [], "erreurs": erreurs}


def valider_payload_complet(payload: Any) -> dict[str, Any]:
    """Agrège les erreurs des champs connus sans interrompre la validation."""
    if not isinstance(payload, Mapping):
        return {"ok": False, "erreurs": {"payload": "objet attendu"}}
    erreurs: dict[str, str] = {}
    controles = {
        "titre": valider_titre_ticket(payload.get("titre")),
        "description": isinstance(payload.get("description"), str)
        and bool(payload.get("description", "").strip()),
        "priorite": valider_priorite(payload.get("priorite")),
        "filiale": valider_filiale(payload.get("filiale")),
        "langue": valider_code_langue(payload.get("langue")),
        "telephone": valider_telephone_maroc(payload.get("telephone")),
        "client": valider_numero_client(payload.get("client")),
    }
    for champ, valide in controles.items():
        if not valide:
            erreurs[champ] = f"champ {champ} invalide"
    for champ in payload:
        if champ not in CHAMPS_PAYLOAD:
            erreurs.setdefault(str(champ), "champ non reconnu")
    return {"ok": not erreurs, "erreurs": erreurs}


def detecter_spam_soumission(
    texte: Any,
    soumissions_recentes: Iterable[str] = (),
) -> bool:
    """Signale une expression promotionnelle ou une répétition récente."""
    if not isinstance(texte, str):
        return True
    normalise = _texte_normalise(texte).casefold()
    if not normalise or any(mot in normalise for mot in MOTS_SPAM):
        return True
    recent = {_texte_normalise(item).casefold() for item in soumissions_recentes}
    return normalise in recent


def valider_montant_remboursement(montant: Any, plafond: float = 5000.0) -> bool:
    """Vérifie qu'un remboursement respecte le plafond autorisé."""
    if isinstance(montant, bool) or not isinstance(montant, (int, float)):
        return False
    return montant <= plafond


def valider_priorite(priorite: Any) -> str | None:
    """Retourne le code de priorité canonique s'il est reconnu."""
    if not isinstance(priorite, str):
        return None
    if priorite in PRIORITES_AUTORISEES:
        return priorite.upper()
    return None


def valider_email_client(email: Any) -> bool:
    """Vérifie l'adresse email de contact saisie par le client."""
    return isinstance(email, str) and "@" in email


def detecter_ticket_doublon(
    titre_nouveau: Any,
    titres_existants: Iterable[str],
) -> bool:
    """Indique si le titre soumis figure déjà dans l'historique fourni."""
    if not isinstance(titre_nouveau, str):
        return False
    return titre_nouveau in titres_existants


def _convertir_date(valeur: Any) -> date | None:
    """Convertit une date ISO, une date ou une datetime en date."""
    if isinstance(valeur, datetime):
        return valeur.date()
    if isinstance(valeur, date):
        return valeur
    if isinstance(valeur, str):
        try:
            return date.fromisoformat(valeur.strip())
        except ValueError:
            return None
    return None


def valider_plage_dates_ticket(date_debut: Any, date_fin: Any) -> bool:
    """Vérifie la présence et le format des deux bornes de date."""
    debut = _convertir_date(date_debut)
    fin = _convertir_date(date_fin)
    return debut is not None and fin is not None


def extraire_codes_erreur(texte: Any) -> list[str]:
    """Extrait les codes d'erreur internes sans répéter les occurrences."""
    if not isinstance(texte, str):
        return []
    return list(dict.fromkeys(re.findall(r"\bERR-(?:TCK|FAC)-\d{3}\b", texte.upper())))


def valider_code_resolution(code: Any, codes_autorises: Iterable[str]) -> bool:
    """Vérifie qu'un code de résolution figure dans le catalogue actif."""
    return isinstance(code, str) and code.strip().upper() in set(codes_autorises)


def valider_identifiant_agent(identifiant: Any) -> bool:
    """Accepte les identifiants d'agent de type AGT- suivi de cinq chiffres."""
    return isinstance(identifiant, str) and bool(
        re.fullmatch(r"AGT-\d{5}", identifiant.strip().upper())
    )


def valider_motif_transfert(motif: Any, longueur_min: int = 12) -> bool:
    """Exige une justification lisible pour un transfert de ticket."""
    return (
        isinstance(motif, str)
        and len(_texte_normalise(motif)) >= longueur_min
        and any(caractere.isalpha() for caractere in motif)
    )


def valider_liste_destinataires(destinataires: Any, maximum: int = 20) -> bool:
    """Valide une liste de destinataires sans doublons."""
    if not isinstance(destinataires, (list, tuple)) or not 1 <= len(destinataires) <= maximum:
        return False
    if any(not isinstance(item, str) or not item.strip() for item in destinataires):
        return False
    canoniques = [item.strip().casefold() for item in destinataires]
    return len(canoniques) == len(set(canoniques))


def valider_commentaire_interne(commentaire: Any, longueur_max: int = 2_000) -> bool:
    """Vérifie les limites du commentaire interne."""
    if not isinstance(commentaire, str):
        return False
    valeur = _texte_normalise(commentaire)
    return 3 <= len(valeur) <= longueur_max


def valider_temps_estime(minutes: Any) -> bool:
    """Vérifie un temps d'intervention compris entre une minute et 30 jours."""
    return (
        isinstance(minutes, int)
        and not isinstance(minutes, bool)
        and 1 <= minutes <= 43_200
    )


def valider_canal_entree(canal: Any) -> bool:
    """Vérifie le canal d'origine du ticket."""
    canaux = {"portail", "email", "telephone", "api", "import"}
    return isinstance(canal, str) and canal.strip().casefold() in canaux


def valider_version_application(version: Any) -> bool:
    """Vérifie une version sémantique simplifiée de l'application."""
    return isinstance(version, str) and bool(
        re.fullmatch(r"\d{1,3}\.\d{1,3}\.\d{1,3}", version.strip())
    )


def valider_code_postal_maroc(code_postal: Any) -> bool:
    """Vérifie le format numérique à cinq chiffres d'un code postal."""
    return isinstance(code_postal, str) and bool(
        re.fullmatch(r"\d{5}", code_postal.strip())
    )


def valider_montant_positive(montant: Any, maximum: float = 1_000_000.0) -> bool:
    """Valide les montants génériques non nuls pour les formulaires."""
    if isinstance(montant, bool) or not isinstance(montant, (int, float)):
        return False
    return 0 < montant <= maximum


def valider_lien_externe(lien: Any) -> bool:
    """Autorise uniquement les liens HTTP(S) sans espaces de contrôle."""
    if not isinstance(lien, str) or any(c.isspace() for c in lien):
        return False
    return lien.startswith(("https://", "http://"))


def valider_reference_facture(reference: Any) -> bool:
    """Vérifie une référence de facture de démonstration."""
    return isinstance(reference, str) and bool(
        re.fullmatch(r"FAC-\d{4}-\d{6}", reference.strip().upper())
    )


def valider_champ_texte(
    valeur: Any,
    longueur_min: int = 1,
    longueur_max: int = 500,
) -> bool:
    """Valide une chaîne après normalisation des espaces."""
    if not isinstance(valeur, str):
        return False
    texte = _texte_normalise(valeur)
    return longueur_min <= len(texte) <= longueur_max


def valider_liste_filiales(filiales: Any) -> bool:
    """Vérifie une liste non vide de filiales connues et non répétées."""
    if not isinstance(filiales, (list, tuple)) or not filiales:
        return False
    normalisees = [str(item).strip().upper() for item in filiales]
    return all(item in FILIALES_AUTORISEES for item in normalisees) and len(
        normalisees
    ) == len(set(normalisees))


def valider_piece_jointe_batch(pieces: Any) -> dict[str, Any]:
    """Retourne les résultats détaillés d'un lot de pièces jointes."""
    if not isinstance(pieces, Sequence) or isinstance(pieces, (str, bytes)):
        return {"ok": False, "valides": [], "erreurs": ["liste attendue"]}
    valides = []
    erreurs = []
    for indice, piece in enumerate(pieces):
        if valider_piece_jointe(piece):
            valides.append(indice)
        else:
            erreurs.append(f"pièce {indice}: invalide")
    return {"ok": not erreurs, "valides": valides, "erreurs": erreurs}


def valider_evenement_audit(evenement: Any) -> bool:
    """Vérifie la forme minimale d'un événement d'audit."""
    requis = {"horodatage", "acteur", "action", "reference", "empreinte"}
    return isinstance(evenement, Mapping) and requis.issubset(evenement)


def normaliser_nom_fichier(nom: Any) -> str | None:
    """Retourne le nom de fichier nettoyé, sans chemin de répertoire."""
    if not isinstance(nom, str):
        return None
    valeur = nom.replace("\\", "/").split("/")[-1].strip()
    if not valeur or valeur in {".", ".."} or "\x00" in valeur:
        return None
    return valeur

# BEGIN GENERATED VALIDATION_REFERENCE
