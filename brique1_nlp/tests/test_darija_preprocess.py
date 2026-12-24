"""Tests unitaires Brique 1 - darija_norm.py et preprocess.py."""

from __future__ import annotations

from brique1_nlp.darija_norm import canonicaliser_darija
from brique1_nlp.preprocess import preprocess


def test_canonicaliser_variantes_darija_arabizi() -> None:
    texte = "Wash kifash salaaaam 3lash hadshi makhdamsh bzffff?"
    out = canonicaliser_darija(texte)
    assert "wach" in out
    assert "kifach" in out
    assert "salam" in out
    assert "3lach" in out
    assert "hadchi" in out
    assert "makhdamch" in out


def test_canonicaliser_preserve_code_et_identifiants_python() -> None:
    texte = (
        "Wash `cloturer_ticket` et myHashValue dans tickets/validation.py khdamin?\n"
        "```python\n"
        "def wash_sh_value(hash_id):\n"
        "    return hash_id == 379\n"
        "```"
    )
    out = canonicaliser_darija(texte)
    assert "wach" in out
    assert "`cloturer_ticket`" in out
    assert "myHashValue" in out
    assert "tickets/validation.py" in out
    assert "def wash_sh_value(hash_id):" in out
    assert "return hash_id == 379" in out


def test_canonicaliser_ne_casse_pas_mots_francais_et_anglais() -> None:
    texte = "Le script bash fait un push et un hash sur la branche."
    out = canonicaliser_darija(texte)
    assert "bash" in out
    assert "push" in out
    assert "hash" in out


def test_preprocess_retourne_format_exact() -> None:
    res = preprocess("Wach Ã©tudiant 3lach test_validation makhdamsh ?")
    assert set(res.keys()) == {"texte_propre", "texte_canonicalise", "fertilite_estimee"}
    assert "étudiant" in res["texte_propre"]
    assert "wach" in res["texte_canonicalise"]
    assert "3lach" in res["texte_canonicalise"]
    assert "test_validation" in res["texte_canonicalise"]
    assert isinstance(res["fertilite_estimee"], float)
    assert res["fertilite_estimee"] >= 1.0
