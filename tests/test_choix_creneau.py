"""Reconnaissance du creneau choisi par le client."""

from datetime import datetime

import pytest

from agent.choix_creneau import horaire_demande, reconnaitre, sans_citation
from agent.tools.regles import FUSEAU

PROPOSES = [datetime(2026, 11, 26, 15, 0, tzinfo=FUSEAU),     # jeudi 26/11 15h00
            datetime(2026, 11, 26, 16, 45, tzinfo=FUSEAU),    # jeudi 26/11 16h45
            datetime(2026, 11, 28, 10, 0, tzinfo=FUSEAU)]     # samedi 28/11 10h00


@pytest.mark.parametrize("texte, attendu", [
    ("Bonjour, jeudi 16h45 me convient parfaitement.", 1),
    ("Je prends le créneau de 15h.", 0),
    ("Va pour 16:45 alors, merci", 1),
    ("Samedi c'est parfait !", 2),
    ("Le 28/11 svp", 2),
    ("Je choisis le deuxième créneau.", 1),
    ("Le premier créneau me va.", 0),
    ("Option 3 merci", 2),
    ("Waaw, jeudi à 15 heures. Jërëjëf", 0),
])
def test_choix_reconnu(texte, attendu):
    choix = reconnaitre(texte, PROPOSES)
    assert choix.statut == "choisi" and choix.creneau == PROPOSES[attendu]


def test_jeudi_seul_est_ambigu():
    choix = reconnaitre("Jeudi m'arrange.", PROPOSES)
    assert choix.statut == "ambigu" and len(choix.candidats) == 2


def test_heure_non_proposee_est_ambigue():
    assert reconnaitre("Est-ce possible à 11h ?", PROPOSES).statut == "ambigu"


@pytest.mark.parametrize("texte", [
    "Aucun de ces créneaux ne me convient.",
    "Je ne suis pas disponible, avez-vous d'autres dates ?",
    "Finalement j'annule, merci.",
])
def test_refus(texte):
    assert reconnaitre(texte, PROPOSES).statut == "refus"


def test_refus_et_heure_ensemble_reste_ambigu():
    assert reconnaitre("16h45 ne me convient pas", PROPOSES).statut == "ambigu"


def test_sans_indication():
    assert reconnaitre("Merci pour votre réponse rapide.", PROPOSES).statut == "aucun"


def test_message_cite_ignore():
    texte = ("Parfait pour samedi.\n\nLe lun. 23 nov. 2026, Sama Ker a écrit :\n"
             "> jeudi 26/11 a 15h00\n> jeudi 26/11 a 16h45")
    assert "16h45" not in sans_citation(texte)
    assert reconnaitre(texte, PROPOSES).creneau == PROPOSES[2]


# reponse reelle d'un client Gmail : ligne d'attribution coupee en deux, avec une heure (09:39)
REPONSE_GMAIL = ("Jeudi 16h\r\n\r\nLe lun. 23 nov. 2026 à 09:39, Agence Sama Ker <agence@test.sn> a\r\n"
                 "écrit :\r\n\r\n> Créneaux :\r\n> - jeudi 26/11 à 14h00\r\n> - jeudi 26/11 à 15h00\r\n")
LUNDI = datetime(2026, 11, 23, 9, 40, tzinfo=FUSEAU)


def test_attribution_coupee_sur_deux_lignes_retiree():
    propre = sans_citation(REPONSE_GMAIL)
    assert "09:39" not in propre and "14h00" not in propre and "Jeudi 16h" in propre


def test_horaire_precis_hors_propositions():
    assert horaire_demande(REPONSE_GMAIL, PROPOSES, LUNDI) == datetime(2026, 11, 26, 16, 0, tzinfo=FUSEAU)
    assert horaire_demande("Le 27/11 à 10h30 ?", PROPOSES, LUNDI) == datetime(2026, 11, 27, 10, 30, tzinfo=FUSEAU)
    assert horaire_demande("Mardi à 11h", [], LUNDI) == datetime(2026, 11, 24, 11, 0, tzinfo=FUSEAU)


def test_horaire_precis_absent_ou_refuse():
    assert horaire_demande("Jeudi m'arrange", PROPOSES, LUNDI) is None             # pas d'heure
    assert horaire_demande("16h ou 17h ?", PROPOSES, LUNDI) is None                # pas de jour, deux heures
    assert horaire_demande("Jeudi 16h ne me convient pas", PROPOSES, LUNDI) is None