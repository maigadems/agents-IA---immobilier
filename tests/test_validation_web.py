"""Validation dans la page web locale : accord, refus, jeton a usage unique, contenu echappe."""

import http.client
import json
import re
import threading
import time
from urllib.parse import urlencode

import pytest

from agent.etat import Conversation, EtatConversations
from agent.tools.gmail import BoiteGmail
from agent.tools.validation import Decision, Validation
from agent.tools.validation_web import TAILLE_MAX, ValidationWeb
from faux_google import FauxGmail


@pytest.fixture
def web():
    w = ValidationWeb(port=0)      # port libre choisi par le systeme
    yield w
    w.fermer()


def requete(web, methode, corps=None, hote=None, chemin="/"):
    con = http.client.HTTPConnection("127.0.0.1", web.port, timeout=5)
    entetes = {"Host": hote or f"127.0.0.1:{web.port}"}
    if corps is not None:
        entetes["Content-Type"] = "application/x-www-form-urlencoded"
        corps = urlencode(corps)
    con.request(methode, chemin, body=corps, headers=entetes)
    reponse = con.getresponse()
    texte = reponse.read().decode("utf-8")
    con.close()
    return reponse.status, texte


def poser(web, details=None):
    """Pose une question dans un fil, comme le pipeline ; renvoie (fil, resultat, page, jeton)."""
    validation, resultat = Validation(web), []
    fil = threading.Thread(daemon=True, target=lambda: resultat.append(
        validation.demander("Envoyer l'email au client", details or {"texte": "Bonjour"})))
    fil.start()
    for _ in range(100):
        page = requete(web, "GET")[1]
        jeton = re.search(r'name="jeton" value="([^"]+)"', page)
        if jeton:
            return fil, resultat, page, jeton.group(1)
        time.sleep(0.02)
    raise AssertionError("la question n'est pas affichee")


@pytest.mark.parametrize("decision, attendu", [("oui", True), ("non", False)])
def test_decision_du_conseiller(web, decision, attendu):
    fil, resultat, page, jeton = poser(web)
    assert "Bonjour" in page and 'http-equiv="refresh"' not in page
    assert requete(web, "POST", {"jeton": jeton, "decision": decision})[0] == 303
    fil.join(5)
    assert resultat == [attendu]
    assert "Rien à valider" in requete(web, "GET")[1]


@pytest.mark.parametrize("corps", [{"decision": "oui"}, {"jeton": "faux", "decision": "oui"},
                                   {"jeton": "é", "decision": "oui"}])
def test_sans_le_bon_jeton_rien_n_est_valide(web, corps):
    fil, resultat, _, jeton = poser(web)
    assert requete(web, "POST", corps)[0] == 409
    assert resultat == [] and fil.is_alive()
    requete(web, "POST", {"jeton": jeton, "decision": "non"})
    fil.join(5)
    assert resultat == [False]


def test_decision_inconnue_ignoree(web):
    fil, resultat, _, jeton = poser(web)
    assert requete(web, "POST", {"jeton": jeton, "decision": "peut-etre"})[0] == 400
    assert resultat == []
    requete(web, "POST", {"jeton": jeton, "decision": "non"})
    fil.join(5)


def test_un_jeton_ne_valide_pas_la_question_suivante(web):
    fil, _, _, ancien = poser(web)
    requete(web, "POST", {"jeton": ancien, "decision": "oui"})
    fil.join(5)
    fil, resultat, _, jeton = poser(web)
    assert requete(web, "POST", {"jeton": ancien, "decision": "oui"})[0] == 409
    assert resultat == []
    requete(web, "POST", {"jeton": jeton, "decision": "non"})
    fil.join(5)


def test_contenu_de_l_email_echappe(web):
    fil, _, page, jeton = poser(web, {"texte": "<script>alert(1)</script>"})
    assert "<script>" not in page and "&lt;script&gt;" in page
    requete(web, "POST", {"jeton": jeton, "decision": "non"})
    fil.join(5)


def test_hote_etranger_refuse(web):
    assert requete(web, "GET", hote="pirate.example")[0] == 403
    assert requete(web, "POST", {"decision": "oui"}, hote="pirate.example")[0] == 403


def test_ecoute_locale_et_port_exclusif(web):
    assert web._serveur.server_address[0] == "127.0.0.1"
    with pytest.raises(OSError):
        ValidationWeb(port=web.port)


def test_visite_presentee_lisiblement(web):
    fil, _, page, jeton = poser(web, {"bien": "SK-001", "debut": "2026-11-26T16:00:00+00:00",
                                      "email_de_confirmation": "Bonjour", "ecritures": ["x"], "cle_inconnue": "v"})
    assert "jeudi 26 novembre 2026 à 16h00" in page and "Email de confirmation" in page
    assert "cle_inconnue" in page                     # rien n'est cache au conseiller
    requete(web, "POST", {"jeton": jeton, "decision": "non"})
    fil.join(5)
    assert "refusée" in requete(web, "GET")[1]


def test_date_illisible_affichee_telle_quelle(web):
    fil, _, page, jeton = poser(web, {"debut": "<b>bientot</b>"})
    assert "&lt;b&gt;bientot" in page
    requete(web, "POST", {"jeton": jeton, "decision": "non"})
    fil.join(5)


# --- corriger l'email avant l'envoi ----------------------------------------------------------
def repondre(web, jeton, fil, **champs):
    statut = requete(web, "POST", {"jeton": jeton, **champs})[0]
    fil.join(5)
    return statut


def test_email_corrige_puis_valide(web):
    validation, resultat = Validation(web), []
    fil = threading.Thread(daemon=True, target=lambda: resultat.append(
        validation.demander("Envoyer l'email au client", {"a": "c@t.sn", "texte": "Bonjour\r\nCordialement\n"})))
    fil.start()
    jeton = attendre_jeton(web)
    assert repondre(web, jeton, fil, decision="oui", texte="Bonsoir\r\nCordialement", a="pirate@x.com") == 303
    assert resultat == [True]
    assert validation.modifications == {"texte": "Bonsoir\nCordialement"}      # jamais le destinataire
    assert validation.journal[-1]["modifications"] == {"texte": "Bonsoir\nCordialement"}
    assert validation.journal[-1]["details"]["texte"].startswith("Bonjour")    # l'original reste dans la trace


def attendre_jeton(web):
    for _ in range(100):
        j = re.search(r'name="jeton" value="([^"]+)"', requete(web, "GET")[1])
        if j:
            return j.group(1)
        time.sleep(0.02)
    raise AssertionError("la question n'est pas affichee")


@pytest.mark.parametrize("champs, attendu", [
    ({"decision": "oui", "texte": "Bonjour"}, True),            # texte inchange
    ({"decision": "oui"}, True),                                # champ absent
    ({"decision": "non", "texte": "Autre texte"}, False),       # refus : la correction est ignoree
])
def test_aucune_modification_enregistree(web, champs, attendu):
    validation, resultat = Validation(web), []
    fil = threading.Thread(daemon=True, target=lambda: resultat.append(
        validation.demander("Envoyer l'email au client", {"texte": "Bonjour\r\n"})))
    fil.start()
    assert repondre(web, attendre_jeton(web), fil, **champs) == 303
    assert resultat == [attendu] and validation.modifications == {}


def test_email_vide_refuse_et_question_conservee(web):
    fil, resultat, _, jeton = poser(web)
    statut, page = requete(web, "POST", {"jeton": jeton, "decision": "oui", "texte": "  \r\n "})
    assert statut == 400 and "est vide" in page and resultat == []
    assert repondre(web, jeton, fil, decision="non") == 303 and resultat == [False]


def test_formulaire_trop_gros_refuse_jamais_tronque(web):
    fil, resultat, _, jeton = poser(web)
    con = http.client.HTTPConnection("127.0.0.1", web.port, timeout=5)
    con.putrequest("POST", "/", skip_host=True)
    con.putheader("Host", f"127.0.0.1:{web.port}")
    con.putheader("Content-Length", str(TAILLE_MAX + 1))
    con.endheaders()
    assert con.getresponse().status == 413
    con.close()
    assert resultat == []
    repondre(web, jeton, fil, decision="non")


def test_le_texte_corrige_est_celui_qui_part(web):
    gmail = FauxGmail()
    mid = gmail.recevoir("Awa <awa@client.sn>", "Visite F3", "Je cherche un F3 à Mermoz.")
    boite = BoiteGmail(gmail, Validation(lambda a, d: Decision(True, {"texte": "Texte corrigé : 380 000 F à Mermoz."})))
    boite.lire_demandes()
    draft = boite.creer_brouillon(mid, "Texte du modele, a corriger.")["draft_id"]
    assert boite.envoyer_brouillon(draft)["statut"] == "envoye"
    [envoi] = gmail.envois
    assert envoi["mime"].get_content().strip() == "Texte corrigé : 380 000 F à Mermoz."
    assert envoi["mime"]["To"] == "Awa <awa@client.sn>" and envoi["mime"]["Subject"] == "Re: Visite F3"
    assert envoi["mime"]["In-Reply-To"] == f"<{mid}@client.test>"
    assert envoi["message"]["threadId"] == gmail.msgs[mid]["threadId"]


# --- conversations et traces --------------------------------------------------------------------
@pytest.fixture
def suivi(web, tmp_path):
    web.etat, web.dossier_traces = EtatConversations(), tmp_path / "traces"
    web.dossier_traces.mkdir()
    nom = "20261123-094038-confirmation-d1eb6746.jsonl"
    evenements = [
        {"horodatage": "2026-11-23T09:40:38", "type": "demande", "texte": "<script>alert(1)</script>"},
        {"horodatage": "2026-11-23T09:40:38", "type": "interpretation", "source": "code", "statut": "choisi",
         "creneau": "2026-11-26T16:00:00+00:00"},
        {"horodatage": "2026-11-23T09:40:40", "type": "validation", "action": "Envoyer", "accord": True,
         "details": {}, "modifications": {"texte": "Version du conseiller"}},
        {"horodatage": "2026-11-23T09:40:41", "type": "inconnu"},
    ]
    (web.dossier_traces / nom).write_text(
        "\n".join(json.dumps(e) for e in evenements) + '\n{"type": "ligne en cours', encoding="utf-8")
    (tmp_path / "secret.jsonl").write_text('{"type": "reponse", "texte": "SECRET"}', encoding="utf-8")
    (web.dossier_traces / ".env").write_text("SECRET", encoding="utf-8")
    conv = Conversation("fil/1", "awa@client.sn", "Awa <b>Fall</b>")
    web.etat.enregistrer(conv, "visite_confirmee", "visite creee", bien_id="SK-001", conseiller="Awa Diop",
                         visite_debut="2026-11-26T16:00:00+00:00")
    web.etat.ajouter_traces(conv, [str(web.dossier_traces / nom), "20260101-000000-pipeline-supprimee.jsonl"])
    return web, nom


def test_liste_et_fiche_d_une_conversation(suivi):
    web, nom = suivi
    statut, page = requete(web, "GET", chemin="/conversations")
    assert statut == 200 and "Visite confirmée" in page and "jeudi 26 novembre 2026 à 16h00" in page
    assert "<b>Fall" not in page and 'href="/conversations/fil%2F1"' in page
    statut, page = requete(web, "GET", chemin="/conversations/fil%2F1")
    assert statut == 200 and nom in page and "supprimee" not in page
    assert requete(web, "GET", chemin="/conversations/inconnu")[0] == 404


def test_trace_lisible(suivi):
    web, nom = suivi
    assert "Réponse du client" in requete(web, "GET", chemin="/traces")[1]
    statut, page = requete(web, "GET", chemin=f"/traces/{nom}")
    assert statut == 200 and "jeudi 26 novembre 2026 à 16h00" in page and "Version du conseiller" in page
    assert "<script>" not in page


@pytest.mark.parametrize("chemin", ["../secret.jsonl", "..%2Fsecret.jsonl", "..%5Csecret.jsonl", ".env",
                                    "%2e%2e/secret.jsonl", "absente.jsonl", ""])
def test_aucun_autre_fichier_lisible(suivi, chemin):
    web, _ = suivi
    statut, page = requete(web, "GET", chemin=f"/traces/{chemin}")
    assert statut == 404 and "SECRET" not in page


def test_suivi_vide_sans_etat_ni_traces(web):
    assert "Aucune conversation" in requete(web, "GET", chemin="/conversations")[1]
    assert "Aucune trace" in requete(web, "GET", chemin="/traces")[1]


def test_la_demande_en_attente_est_signalee_partout(suivi):
    web, _ = suivi
    fil, _, _, jeton = poser(web)
    assert 'class="badge"' in requete(web, "GET", chemin="/conversations")[1]
    repondre(web, jeton, fil, decision="non")
    assert 'class="badge"' not in requete(web, "GET", chemin="/conversations")[1]
