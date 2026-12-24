import pytest

from brique3_rag.depot_entreprise.tickets import validation as v


SAINS = [
    pytest.param(v.valider_titre_ticket, ("Erreur API",), True, None, id="titre-simple"),
    pytest.param(v.valider_titre_ticket, ("   ",), False, None, id="titre-vide"),
    pytest.param(v.normaliser_reference_ticket, ("42",), "TCK-00042", None, id="reference-numerique"),
    pytest.param(v.normaliser_reference_ticket, ("ticket_42",), "TCK-00042", None, id="reference-prefixe"),
    pytest.param(v.normaliser_reference_ticket, ("TCK-0",), None, None, id="reference-zero"),
    pytest.param(v.normaliser_reference_ticket, (10042,), "TCK-10042", None, id="reference-entiere"),
    pytest.param(v.valider_piece_jointe, ({"nom": "rapport.pdf", "taille_ko": 20},), True, None, id="piece-pdf"),
    pytest.param(v.valider_piece_jointe, ({"nom": "capture.PNG", "taille_ko": 500},), True, None, id="piece-image"),
    pytest.param(v.valider_piece_jointe, ({"nom": "archive.pdf.exe", "taille_ko": 20},), False, None, id="double-extension"),
    pytest.param(v.valider_piece_jointe, ({"nom": "large.csv", "taille_ko": 10241},), False, None, id="piece-trop-grande"),
    pytest.param(v.valider_tags, (["api", "facturation"],), True, None, id="tags-distincts"),
    pytest.param(v.valider_tags, (["API", "api"],), False, None, id="tags-doublons"),
    pytest.param(v.valider_filiale, ("fes",), True, None, id="filiale-casse"),
    pytest.param(v.valider_filiale, ("FES-UNKNOWN",), False, None, id="filiale-inconnue"),
    pytest.param(v.valider_code_langue, ("darija",), True, None, id="langue-darija"),
    pytest.param(v.valider_code_langue, ("ES",), False, None, id="langue-inconnue"),
    pytest.param(v.valider_telephone_maroc, ("+212 600 123 456",), True, None, id="telephone-international"),
    pytest.param(v.valider_telephone_maroc, ("+33123456789",), False, None, id="telephone-hors-maroc"),
    pytest.param(v.valider_numero_client, ("CLI-000042",), True, None, id="client-canonique"),
    pytest.param(v.valider_numero_client, ("client-42",), False, None, id="client-invalide"),
    pytest.param(v.detecter_spam_soumission, ("Le service API est lent.",), False, None, id="spam-texte-normal"),
    pytest.param(v.detecter_spam_soumission, ("Le service est lent.", ["Le service est lent."]), True, None, id="spam-repetition"),
    pytest.param(v.extraire_codes_erreur, ("ERR-TCK-004 et err-fac-020",), ["ERR-TCK-004", "ERR-FAC-020"], None, id="codes-erreur"),
    pytest.param(v.valider_code_resolution, ("res-resolu", {"RES-RESOLU"}), True, None, id="resolution-canonique"),
    pytest.param(v.valider_identifiant_agent, ("AGT-00042",), True, None, id="agent-canonique"),
    pytest.param(v.valider_motif_transfert, ("Incident transmis à l'équipe API",), True, None, id="motif-transfert"),
    pytest.param(v.valider_liste_destinataires, (["support@demo.ma", "qa@demo.ma"],), True, None, id="destinataires-uniques"),
    pytest.param(v.valider_commentaire_interne, ("Diagnostic confirmé.",), True, None, id="commentaire-interne"),
    pytest.param(v.valider_temps_estime, (60,), True, None, id="temps-estime"),
    pytest.param(v.valider_canal_entree, ("Portail",), True, None, id="canal-portail"),
    pytest.param(v.valider_version_application, ("3.8.0",), True, None, id="version-semver"),
    pytest.param(v.valider_version_application, ("3.8",), False, None, id="version-incomplete"),
    pytest.param(v.valider_code_postal_maroc, ("30000",), True, None, id="code-postal"),
    pytest.param(v.valider_montant_positive, (120.50,), True, None, id="montant-positif"),
    pytest.param(v.valider_montant_positive, (-1,), False, None, id="montant-negatif-generique"),
    pytest.param(v.valider_lien_externe, ("https://docs.example.test/guide",), True, None, id="lien-https"),
    pytest.param(v.valider_reference_facture, ("FAC-2026-000042",), True, None, id="reference-facture"),
    pytest.param(v.valider_champ_texte, ("Résumé de panne", 3, 80), True, None, id="champ-texte"),
    pytest.param(v.valider_liste_filiales, (["FES", "RABAT"],), True, None, id="liste-filiales"),
    pytest.param(v.valider_email_client, ("client@example.test",), True, None, id="email-canonique"),
    pytest.param(v.valider_priorite, ("p1",), "P1", None, id="priorite-canonique"),
    pytest.param(v.valider_montant_remboursement, (120.0,), True, None, id="remboursement-sous-plafond"),
    pytest.param(v.valider_plage_dates_ticket, ("2026-01-01", "2026-01-02"), True, None, id="plage-date-ordonnee"),
    pytest.param(v.detecter_ticket_doublon, ("Erreur API", ["Erreur API"]), True, None, id="doublon-identique"),
    pytest.param(v.normaliser_nom_fichier, (r"C:\temp\rapport.pdf",), "rapport.pdf", None, id="nom-sans-chemin"),
    pytest.param(v.valider_piece_jointe_batch, ([{"nom": "a.pdf", "taille_ko": 1}],), True, "ok", id="lot-pieces-valides"),
    pytest.param(v.valider_evenement_audit, ({"horodatage": "2026-01-01", "acteur": "agent", "action": "cloture", "reference": "TCK-1", "empreinte": "abc"},), True, None, id="evenement-audit"),
    pytest.param(v.nettoyer_description_ticket, ("<script>alert(1)</script>",), "&lt;script&gt;alert(1)&lt;/script&gt;", None, id="description-echappee"),
]


@pytest.mark.parametrize("controle,arguments,attendu,cle", SAINS)
def test_validateurs_sains(controle, arguments, attendu, cle):
    resultat = controle(*arguments)
    if cle is not None:
        resultat = resultat[cle]
    assert resultat == attendu


def test_import_csv_accepte_une_ligne_conforme():
    resultat = v.valider_import_lot_csv(
        "titre,description,priorite,filiale\n"
        "Erreur API,Le service est lent,P2,FES\n"
    )
    assert resultat["ok"] is True
    assert len(resultat["lignes"]) == 1
    assert resultat["erreurs"] == []


def test_import_csv_signale_les_colonnes_manquantes():
    resultat = v.valider_import_lot_csv("titre,description\nPanne,API\n")
    assert resultat["ok"] is False
    assert "colonnes manquantes" in resultat["erreurs"][0]


def test_payload_complet_agrege_les_champs_invalides():
    resultat = v.valider_payload_complet(
        {
            "titre": "",
            "description": "",
            "priorite": "p1",
            "filiale": "FES",
            "langue": "FR",
            "telephone": "0600000000",
            "client": "CLI-000001",
        }
    )
    assert resultat["ok"] is False
    assert set(resultat["erreurs"]) == {"titre", "description"}


def test_nettoyage_description_refuse_un_type_invalide():
    with pytest.raises(TypeError):
        v.nettoyer_description_ticket(None)


def test_montant_negatif_est_refuse():
    assert v.valider_montant_remboursement(-150.0) is False
    assert v.valider_montant_remboursement(0.0) is False


def test_priorite_majuscule_est_acceptee():
    assert v.valider_priorite("P1") == "P1"
    assert v.valider_priorite(" p2 ") == "P2"


def test_email_sans_point_domaine_est_refuse():
    assert v.valider_email_client("agent@serveur") is False
    assert v.valider_email_client(" agent@example.test ") is False


def test_doublon_insensible_casse_et_espaces():
    assert v.detecter_ticket_doublon(
        "  Connexion   lente ",
        ["connexion lente"],
    ) is True


def test_plage_dates_inversee_est_refusee():
    assert v.valider_plage_dates_ticket("2026-02-10", "2026-02-09") is False

# BEGIN GENERATED VALIDATION_TEST_REFERENCE
