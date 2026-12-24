"""Moteur de facturation fictif conforme aux règles de démonstration ILIACode."""

from __future__ import annotations

import csv
import io
import re
from dataclasses import dataclass
from datetime import date, timedelta
from decimal import Decimal, InvalidOperation, ROUND_HALF_UP
from typing import Any, Iterable, Mapping, Sequence


CENTIME = Decimal("0.01")
TAUX_TVA_MAROC = {
    "normal": Decimal("0.20"),
    "transport": Decimal("0.14"),
    "energie": Decimal("0.10"),
    "eau": Decimal("0.07"),
    "exonere": Decimal("0.00"),
}
TAUX_CHANGE_MAD = {
    "MAD": Decimal("1.0000"),
    "EUR": Decimal("10.8500"),
    "USD": Decimal("9.9500"),
}
CODES_PROMO = {
    "ILIACODE10": Decimal("0.10"),
    "FIDELITE5": Decimal("0.05"),
    "ENTERPRISE12": Decimal("0.12"),
}
PLANS_SAAS_MAD = {
    "STARTER": Decimal("990.00"),
    "BUSINESS": Decimal("2900.00"),
    "ENTERPRISE": Decimal("9500.00"),
}
COMPTES_CGNC = {
    "client": "3421",
    "tva_collectee": "4455",
    "vente_service": "7124",
    "banque": "5141",
}


@dataclass(frozen=True)
class LigneFacture:
    """Ligne de facture en monnaie dirham."""

    libelle: str
    quantite: Decimal
    prix_unitaire_ht: Decimal
    taux_tva: Decimal


def decimaliser(valeur: Any) -> Decimal:
    """Convertit une valeur numérique en Decimal sans passer par un float."""
    if isinstance(valeur, bool):
        raise TypeError("un booléen n'est pas un montant")
    try:
        resultat = valeur if isinstance(valeur, Decimal) else Decimal(str(valeur))
    except (InvalidOperation, TypeError, ValueError) as erreur:
        raise ValueError("montant numérique invalide") from erreur
    if not resultat.is_finite():
        raise ValueError("montant fini attendu")
    return resultat


def arrondir_monnaie(valeur: Any) -> Decimal:
    """Arrondit une valeur au centime selon la règle commerciale usuelle."""
    return decimaliser(valeur).quantize(CENTIME, rounding=ROUND_HALF_UP)


def calculer_ttc(
    montant_ht: Any,
    taux_tva: Any = Decimal("0.20"),
) -> Decimal:
    """Calcule le TTC à partir d'un montant HT et d'un taux décimal."""
    ht, taux = decimaliser(montant_ht), decimaliser(taux_tva)
    if ht < 0:
        raise ValueError("le montant hors taxe ne peut pas être négatif")
    if not Decimal("0") <= taux <= Decimal("1"):
        raise ValueError("le taux de TVA doit être compris entre 0 et 1")
    return arrondir_monnaie(ht * (Decimal("1") + taux))


def calculer_tva(montant_ht: Any, taux_tva: Any) -> Decimal:
    """Retourne la seule composante TVA, arrondie au centime."""
    ht, taux = decimaliser(montant_ht), decimaliser(taux_tva)
    if ht < 0 or not Decimal("0") <= taux <= Decimal("1"):
        raise ValueError("montant ou taux de TVA invalide")
    return arrondir_monnaie(ht * taux)


def appliquer_remise(
    montant: Any,
    taux_remise: Any = Decimal("0"),
    bonus_fidelite: Any = Decimal("0"),
    plafond: Any = Decimal("0.15"),
) -> Decimal:
    """Cumule la remise et la fidélité tout en respectant le plafond de 15 %."""
    valeur = decimaliser(montant)
    remise = decimaliser(taux_remise) + decimaliser(bonus_fidelite)
    limite = decimaliser(plafond)
    if valeur < 0 or remise < 0 or limite < 0 or limite > 1:
        raise ValueError("montant ou remise invalide")
    return arrondir_monnaie(valeur * (Decimal("1") - min(remise, limite)))


def appliquer_code_promo(
    montant: Any,
    code: str | None,
    bonus_fidelite: Any = Decimal("0"),
) -> Decimal:
    """Applique un code de démonstration et le bonus fidélité plafonné."""
    if code is None:
        taux = Decimal("0")
    else:
        try:
            taux = CODES_PROMO[code.strip().upper()]
        except (AttributeError, KeyError) as erreur:
            raise ValueError("code promotionnel inconnu") from erreur
    return appliquer_remise(montant, taux, bonus_fidelite)


def convertir_devise(montant: Any, devise_source: str, devise_cible: str) -> Decimal:
    """Convertit MAD, EUR ou USD au moyen des taux pédagogiques fixes."""
    source, cible = devise_source.upper(), devise_cible.upper()
    if source not in TAUX_CHANGE_MAD or cible not in TAUX_CHANGE_MAD:
        raise ValueError("devise non prise en charge")
    valeur = decimaliser(montant)
    if valeur < 0:
        raise ValueError("montant ne peut pas être négatif")
    en_mad = valeur * TAUX_CHANGE_MAD[source]
    return arrondir_monnaie(en_mad / TAUX_CHANGE_MAD[cible])


def ventiler_tva_par_taux(
    lignes: Iterable[LigneFacture | Mapping[str, Any]],
) -> dict[str, Decimal]:
    """Regroupe les montants HT et TVA par taux."""
    ventilation: dict[str, Decimal] = {}
    for ligne in lignes:
        if isinstance(ligne, LigneFacture):
            montant = ligne.quantite * ligne.prix_unitaire_ht
            taux = ligne.taux_tva
        else:
            montant = decimaliser(ligne["quantite"]) * decimaliser(ligne["prix_unitaire_ht"])
            taux = decimaliser(ligne["taux_tva"])
        cle = str(taux)
        ventilation[cle] = ventilation.get(cle, Decimal("0")) + arrondir_monnaie(
            montant * taux
        )
    return {cle: arrondir_monnaie(valeur) for cle, valeur in sorted(ventilation.items())}


def generer_facture_detaillee(
    lignes: Sequence[LigneFacture | Mapping[str, Any]],
    reference: str,
) -> dict[str, Any]:
    """Construit une facture synthétique et ses totaux par taux."""
    if not reference.strip():
        raise ValueError("référence de facture obligatoire")
    total_ht = Decimal("0")
    total_tva = Decimal("0")
    lignes_json = []
    for ligne in lignes:
        if isinstance(ligne, LigneFacture):
            libelle, quantite = ligne.libelle, ligne.quantite
            prix, taux = ligne.prix_unitaire_ht, ligne.taux_tva
        else:
            libelle = str(ligne["libelle"])
            quantite = decimaliser(ligne["quantite"])
            prix = decimaliser(ligne["prix_unitaire_ht"])
            taux = decimaliser(ligne["taux_tva"])
        if quantite <= 0 or prix < 0 or not Decimal("0") <= taux <= Decimal("1"):
            raise ValueError("ligne de facture invalide")
        ht = arrondir_monnaie(quantite * prix)
        tva = calculer_tva(ht, taux)
        total_ht += ht
        total_tva += tva
        lignes_json.append(
            {"libelle": libelle, "quantite": quantite, "ht": ht, "tva": tva, "taux": taux}
        )
    return {
        "reference": reference,
        "lignes": lignes_json,
        "total_ht": arrondir_monnaie(total_ht),
        "total_tva": arrondir_monnaie(total_tva),
        "total_ttc": arrondir_monnaie(total_ht + total_tva),
        "ventilation_tva": ventiler_tva_par_taux(lignes),
    }


def formater_recapitulatif_texte(facture: Mapping[str, Any]) -> str:
    """Produit un récapitulatif lisible sans format dépendant de la locale système."""
    return (
        f"Facture {facture['reference']} | "
        f"HT {decimaliser(facture['total_ht']):.2f} MAD | "
        f"TVA {decimaliser(facture['total_tva']):.2f} MAD | "
        f"TTC {decimaliser(facture['total_ttc']):.2f} MAD"
    )


def enregistrer_paiement(
    facture: Mapping[str, Any],
    montant: Any,
    moyen: str,
    reference: str,
    paiements_existants: Iterable[Mapping[str, Any]] = (),
) -> dict[str, Any]:
    """Enregistre un paiement partiel ou total sans dépasser le solde."""
    montant_decimal = arrondir_monnaie(montant)
    moyens = {"virement", "carte", "cheque", "prelevement"}
    if montant_decimal <= 0 or moyen.casefold() not in moyens or not reference.strip():
        raise ValueError("données de paiement invalides")
    total = decimaliser(facture["total_ttc"])
    deja_paye = sum(
        (decimaliser(item["montant"]) for item in paiements_existants),
        Decimal("0"),
    )
    if deja_paye + montant_decimal > total:
        raise ValueError("le paiement dépasse le solde de la facture")
    return {
        "facture": facture["reference"],
        "montant": montant_decimal,
        "moyen": moyen.casefold(),
        "reference_paiement": reference.strip(),
        "solde_restant": arrondir_monnaie(total - deja_paye - montant_decimal),
    }


def emettre_avoir(
    facture_reference: str,
    montant: Any,
    motif: str,
) -> dict[str, Any]:
    """Crée un avoir fictif associé à une facture et à un motif."""
    valeur = arrondir_monnaie(montant)
    if valeur <= 0 or not facture_reference.strip() or len(motif.strip()) < 8:
        raise ValueError("référence, montant et motif sont requis")
    return {
        "facture": facture_reference,
        "montant_avoir": valeur,
        "motif": motif.strip(),
        "statut": "brouillon",
    }


def rapprocher_releve_bancaire(
    paiements_attendus: Iterable[Mapping[str, Any]],
    lignes_releve: Iterable[Mapping[str, Any]],
) -> dict[str, Any]:
    """Rapproche par référence et montant, sans modifier les entrées."""
    releve = {str(ligne["reference"]): ligne for ligne in lignes_releve}
    rapproches, ecarts = [], []
    for paiement in paiements_attendus:
        reference = str(paiement["reference_paiement"])
        ligne = releve.get(reference)
        if ligne and arrondir_monnaie(ligne["montant"]) == arrondir_monnaie(
            paiement["montant"]
        ):
            rapproches.append(reference)
        else:
            ecarts.append(reference)
    return {"rapproches": rapproches, "ecarts": ecarts}


def calculer_penalite_retard(
    montant: Any,
    jours_retard: int,
) -> Decimal:
    """Applique cinq jours de grâce puis 0,5 % par jour, plafond 10 %."""
    valeur = decimaliser(montant)
    if valeur < 0 or jours_retard < 0:
        raise ValueError("montant et retard doivent être positifs")
    jours_factures = max(0, jours_retard - 5)
    taux = min(Decimal("0.005") * jours_factures, Decimal("0.10"))
    return arrondir_monnaie(valeur * taux)


def determiner_niveau_relance(jours_retard: int) -> str:
    """Retourne le niveau de relance selon les seuils J+15, J+30 et J+60."""
    if jours_retard < 0:
        raise ValueError("jours_retard ne peut pas être négatif")
    if jours_retard >= 60:
        return "SUSPENSION"
    if jours_retard >= 30:
        return "RELANCE_2"
    if jours_retard >= 15:
        return "RELANCE_1"
    return "AUCUNE"


def generer_plan_relances(
    factures: Iterable[Mapping[str, Any]],
    date_reference: date,
) -> list[dict[str, Any]]:
    """Génère les actions de relance échues à la date de référence."""
    plan = []
    for facture in factures:
        echeance = date.fromisoformat(str(facture["echeance"]))
        jours = (date_reference - echeance).days
        niveau = determiner_niveau_relance(jours)
        if niveau != "AUCUNE":
            plan.append({"facture": facture["reference"], "retard_jours": jours, "niveau": niveau})
    return plan


def prix_plan_saas(plan: str) -> Decimal:
    """Retourne le prix mensuel hors taxe du plan demandé."""
    try:
        return PLANS_SAAS_MAD[plan.strip().upper()]
    except (AttributeError, KeyError) as erreur:
        raise ValueError("plan SaaS inconnu") from erreur


def calculer_prorata_changement_plan(
    ancien_plan: str,
    nouveau_plan: str,
    jours_restants: int,
    jours_cycle: int = 30,
) -> Decimal:
    """Calcule le crédit ou supplément au prorata d'un cycle mensuel."""
    if not 0 <= jours_restants <= jours_cycle or jours_cycle <= 0:
        raise ValueError("durée restante invalide")
    difference = prix_plan_saas(nouveau_plan) - prix_plan_saas(ancien_plan)
    return arrondir_monnaie(difference * Decimal(jours_restants) / Decimal(jours_cycle))


def calculer_mrr_et_arr(abonnements: Iterable[Mapping[str, Any]]) -> dict[str, Decimal]:
    """Calcule le revenu mensuel récurrent et son annualisation."""
    mrr = sum(
        (
            prix_plan_saas(str(abonnement["plan"]))
            * int(abonnement.get("sieges", 1))
            for abonnement in abonnements
            if abonnement.get("actif", True)
        ),
        Decimal("0"),
    )
    valeur = arrondir_monnaie(mrr)
    return {"mrr": valeur, "arr": arrondir_monnaie(valeur * 12)}


def convertir_devis_en_facture(
    devis: Mapping[str, Any],
    nouvelle_reference: str,
) -> dict[str, Any]:
    """Convertit une proposition acceptée en brouillon de facture."""
    if devis.get("statut") != "accepte":
        raise ValueError("seul un devis accepté peut être converti")
    facture = dict(devis)
    facture["reference"] = nouvelle_reference
    facture["type"] = "facture"
    facture["statut"] = "brouillon"
    return facture


def generer_ecritures_cgnc(
    facture: Mapping[str, Any],
) -> list[dict[str, Decimal | str]]:
    """Construit les écritures client, TVA collectée et vente de service."""
    ht = arrondir_monnaie(facture["total_ht"])
    tva = arrondir_monnaie(facture["total_tva"])
    ttc = arrondir_monnaie(ht + tva)
    return [
        {"compte": COMPTES_CGNC["client"], "libelle": "Client", "debit": ttc, "credit": Decimal("0")},
        {"compte": COMPTES_CGNC["tva_collectee"], "libelle": "TVA collectée", "debit": Decimal("0"), "credit": tva},
        {"compte": COMPTES_CGNC["vente_service"], "libelle": "Vente de services", "debit": Decimal("0"), "credit": ht},
    ]


def verifier_equilibre_journal(ecritures: Iterable[Mapping[str, Any]]) -> bool:
    """Vérifie l'égalité des totaux débit et crédit."""
    lignes = list(ecritures)
    debit = sum((decimaliser(ligne["debit"]) for ligne in lignes), Decimal("0"))
    credit = sum((decimaliser(ligne["credit"]) for ligne in lignes), Decimal("0"))
    return arrondir_monnaie(debit) == arrondir_monnaie(credit)


def exporter_journal_csv(ecritures: Iterable[Mapping[str, Any]]) -> str:
    """Exporte les écritures avec un séparateur stable et un ordre de colonnes fixe."""
    sortie = io.StringIO(newline="")
    champs = ["compte", "libelle", "debit", "credit"]
    redacteur = csv.DictWriter(sortie, fieldnames=champs, lineterminator="\n")
    redacteur.writeheader()
    for ligne in ecritures:
        redacteur.writerow(
            {
                "compte": ligne["compte"],
                "libelle": ligne["libelle"],
                "debit": f"{decimaliser(ligne['debit']):.2f}",
                "credit": f"{decimaliser(ligne['credit']):.2f}",
            }
        )
    return sortie.getvalue()


def generer_balance_agee(
    factures: Iterable[Mapping[str, Any]],
    date_reference: date,
) -> dict[str, Decimal]:
    """Ventile les soldes en tranches de retard usuelles."""
    resultats = {"a_echeance": Decimal("0"), "1_30": Decimal("0"), "31_60": Decimal("0"), "plus_60": Decimal("0")}
    for facture in factures:
        solde = decimaliser(facture["solde"])
        echeance = date.fromisoformat(str(facture["echeance"]))
        retard = (date_reference - echeance).days
        tranche = (
            "a_echeance" if retard <= 0 else
            "1_30" if retard <= 30 else
            "31_60" if retard <= 60 else
            "plus_60"
        )
        resultats[tranche] += solde
    return {cle: arrondir_monnaie(valeur) for cle, valeur in resultats.items()}


def valider_ice_maroc(ice: Any) -> bool:
    """Vérifie le format de démonstration ICE : quinze chiffres."""
    return isinstance(ice, str) and bool(re.fullmatch(r"\d{15}", ice.strip()))


def valider_mentions_legales_facture(facture: Mapping[str, Any]) -> list[str]:
    """Retourne la liste des mentions réglementaires fictives manquantes."""
    requises = {"reference", "date", "ice_fournisseur", "client", "total_ht", "total_tva"}
    manquantes = sorted(requises - set(facture))
    if "ice_fournisseur" in facture and not valider_ice_maroc(facture["ice_fournisseur"]):
        manquantes.append("ice_fournisseur_format")
    return manquantes


def verifier_continuite_numerotation(references: Sequence[str]) -> bool:
    """Vérifie une suite de références FAC-AAAA-NNNNNN sans rupture."""
    numeros = []
    for reference in references:
        correspondance = re.fullmatch(r"FAC-(\d{4})-(\d{6})", reference)
        if not correspondance:
            return False
        numeros.append((correspondance.group(1), int(correspondance.group(2))))
    if not numeros:
        return True
    numeros.sort()
    annees = {annee for annee, _ in numeros}
    return len(annees) == 1 and all(
        suivant == precedent + 1
        for (_, precedent), (_, suivant) in zip(numeros, numeros[1:])
    )


def detecter_anomalies_facture(
    facture: Mapping[str, Any],
    factures_connues: Iterable[Mapping[str, Any]] = (),
    ancien_iban: str | None = None,
) -> list[str]:
    """Signale les doublons, changements de compte et écarts de prix élevés."""
    alertes = []
    reference = facture.get("reference")
    for connue in factures_connues:
        if connue.get("reference") == reference:
            alertes.append("DOUBLON_REFERENCE")
            break
    if ancien_iban and facture.get("iban") != ancien_iban:
        alertes.append("CHANGEMENT_COORDONNEES_BANCAIRES")
    prix_reference = decimaliser(facture.get("prix_reference", 0))
    prix_facture = decimaliser(facture.get("total_ht", 0))
    if prix_reference > 0 and abs(prix_facture - prix_reference) / prix_reference > Decimal("0.25"):
        alertes.append("ECART_PRIX_SUPERIEUR_25PCT")
    return alertes


def consolider_facturation_groupe(
    factures_par_filiale: Mapping[str, Iterable[Mapping[str, Any]]],
) -> dict[str, Any]:
    """Consolide les montants et volumes par filiale."""
    resultat = {}
    total_groupe = Decimal("0")
    for filiale, factures in sorted(factures_par_filiale.items()):
        lignes = list(factures)
        montant = arrondir_monnaie(
            sum((decimaliser(item["total_ttc"]) for item in lignes), Decimal("0"))
        )
        resultat[filiale] = {"nombre": len(lignes), "total_ttc": montant}
        total_groupe += montant
    return {"filiales": resultat, "total_groupe": arrondir_monnaie(total_groupe)}


def calculer_commissions_ventes(
    montant: Any,
    taux: Any,
    plafond: Any | None = None,
) -> Decimal:
    """Calcule une commission et applique éventuellement un plafond."""
    base, pourcentage = decimaliser(montant), decimaliser(taux)
    if base < 0 or not Decimal("0") <= pourcentage <= Decimal("1"):
        raise ValueError("base ou taux de commission invalide")
    commission = base * pourcentage
    if plafond is not None:
        commission = min(commission, decimaliser(plafond))
    return arrondir_monnaie(commission)


def projeter_tresorerie_90j(
    solde_initial: Any,
    entrees_mensuelles: Any,
    sorties_mensuelles: Any,
) -> list[dict[str, Decimal | int]]:
    """Projette un solde simplifié sur trois périodes de trente jours."""
    solde = decimaliser(solde_initial)
    entrees, sorties = decimaliser(entrees_mensuelles), decimaliser(sorties_mensuelles)
    if min(solde, entrees, sorties) < 0:
        raise ValueError("les valeurs de trésorerie ne peuvent pas être négatives")
    projection = []
    for periode in range(1, 4):
        solde += entrees - sorties
        projection.append({"jour": periode * 30, "solde": arrondir_monnaie(solde)})
    return projection


def calculer_solde_facture(
    total_ttc: Any,
    paiements: Iterable[Any],
) -> Decimal:
    """Retourne le solde restant, en refusant un trop-perçu."""
    total = arrondir_monnaie(total_ttc)
    paye = sum((decimaliser(item) for item in paiements), Decimal("0"))
    if total < 0 or paye < 0 or paye > total:
        raise ValueError("paiements incompatibles avec le total de facture")
    return arrondir_monnaie(total - paye)


def appliquer_taux_tva_maroc(montant_ht: Any, categorie: str) -> dict[str, Decimal]:
    """Calcule les composantes d'une ligne selon la grille TVA pédagogique."""
    try:
        taux = TAUX_TVA_MAROC[categorie.strip().casefold()]
    except (AttributeError, KeyError) as erreur:
        raise ValueError("catégorie TVA inconnue") from erreur
    ht = arrondir_monnaie(montant_ht)
    tva = calculer_tva(ht, taux)
    return {"ht": ht, "taux": taux, "tva": tva, "ttc": arrondir_monnaie(ht + tva)}


def creer_ligne_facture(
    libelle: str,
    quantite: Any,
    prix_unitaire_ht: Any,
    categorie_tva: str,
) -> LigneFacture:
    """Construit une ligne validée en convertissant les valeurs vers Decimal."""
    qte, prix = decimaliser(quantite), decimaliser(prix_unitaire_ht)
    if not libelle.strip() or qte <= 0 or prix < 0:
        raise ValueError("libellé, quantité et prix invalides")
    try:
        taux = TAUX_TVA_MAROC[categorie_tva.strip().casefold()]
    except (AttributeError, KeyError) as erreur:
        raise ValueError("catégorie TVA inconnue") from erreur
    return LigneFacture(libelle.strip(), qte, prix, taux)


def generer_numero_avoir(annee: int, sequence: int) -> str:
    """Formate un numéro d'avoir de démonstration."""
    if not 2000 <= annee <= 2100 or not 1 <= sequence <= 999_999:
        raise ValueError("année ou séquence invalide")
    return f"AV-{annee}-{sequence:06d}"

# BEGIN GENERATED FACTURATION_REFERENCE
