"""Interface web locale du conseiller : valider (et corriger), suivre les conversations, lire les traces.

    python -m agent.main surveiller --web      ->  http://127.0.0.1:8765

Bibliotheque standard uniquement. Le pipeline attend la decision : une seule question a la fois.
Securite :
  - le serveur n'ecoute que sur cette machine (127.0.0.1) et refuse un autre en-tete Host ;
  - chaque question porte un jeton aleatoire a usage unique, exige pour decider : un autre site
    ouvert dans le navigateur ne peut pas valider, ni un formulaire perime valider la suivante ;
  - le contenu des emails et des traces est echappe (pages_web.py), sans aucun JavaScript ;
  - seuls les fichiers .jsonl du dossier de traces sont lisibles, choisis dans sa liste ;
  - le conseiller ne peut corriger que le texte de l'email (validation.MODIFIABLES).
Sans clic explicite sur "Valider", rien n'est ecrit.
"""

from __future__ import annotations

import secrets
import threading
from dataclasses import dataclass, field
from datetime import datetime
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from urllib.parse import parse_qs, unquote, urlsplit

from agent.etat import EtatConversations
from agent.tools import pages_web as pages
from agent.tools.validation import MODIFIABLES, Decision

PORT_DEFAUT = 8765
TAILLE_MAX = 200_000        # octets d'un formulaire ; au-dela, refuse (jamais tronque)
TRACES_AFFICHEES = 60


def _normaliser(texte: str) -> str:
    return texte.replace("\r\n", "\n").strip()


@dataclass
class Question:
    action: str
    details: dict
    jeton: str = field(default_factory=lambda: secrets.token_urlsafe(16))
    decision: Decision = Decision(False)
    tranchee: threading.Event = field(default_factory=threading.Event)


class _Serveur(ThreadingHTTPServer):
    # sous Windows, la reutilisation d'adresse laisserait deux agents partager le meme port
    allow_reuse_address = False
    daemon_threads = True


class ValidationWeb:
    """Decideur de Validation : affiche la question dans une page web et attend la reponse."""

    def __init__(self, port: int = PORT_DEFAUT, etat: EtatConversations | None = None,
                 dossier_traces: Path | None = None) -> None:
        self.etat = etat
        self.dossier_traces = dossier_traces
        self._verrou = threading.Lock()
        self._question: Question | None = None
        self._derniere = ""
        self._serveur = _Serveur(("127.0.0.1", port), self._gestionnaire())
        self.port = self._serveur.server_address[1]
        self.adresse = f"http://127.0.0.1:{self.port}"
        threading.Thread(target=self._serveur.serve_forever, daemon=True).start()

    def __call__(self, action: str, details: dict) -> Decision:
        question = Question(action, details)
        with self._verrou:
            self._question = question
        print(f"[validation] {action} : en attente sur {self.adresse}", flush=True)
        try:
            # attente par petits pas : Ctrl+C reste possible sous Windows (= refus)
            while not question.tranchee.wait(0.5):
                pass
        finally:
            with self._verrou:
                self._question = None
        corrige = " (email corrige)" if question.decision.modifications else ""
        print(f"[validation] {action} : {'ACCORD' + corrige if question.decision else 'REFUS'}", flush=True)
        return question.decision

    def fermer(self) -> None:
        self._serveur.shutdown()
        self._serveur.server_close()

    # --- decision ----------------------------------------------------------------------
    def _en_cours(self) -> Question | None:
        with self._verrou:
            q = self._question
        return None if q is None or q.tranchee.is_set() else q

    def _decider(self, jeton: str, accord: bool, saisies: dict[str, str]) -> tuple[int, str]:
        """(statut HTTP, page) ; 303 = decision prise en compte."""
        with self._verrou:
            q = self._question
            if q is None or q.tranchee.is_set() or not secrets.compare_digest(q.jeton.encode(), jeton.encode()):
                return 409, pages.page("Déjà traitée", pages.message(
                    "Cette demande a déjà été traitée", "Aucune décision n'a été enregistrée.",
                    '<p><a href="/">Voir la demande en cours</a></p>'), "/")
            modifications = {}
            if accord:
                for cle in MODIFIABLES:
                    original = q.details.get(cle)
                    if not isinstance(original, str) or cle not in saisies:
                        continue
                    texte = _normaliser(saisies[cle])
                    if not texte:
                        return 400, pages.page("Email vide", pages.question(
                            q.action, q.details, q.jeton, "L'email est vide : rien n'a été envoyé.",
                            {c: _normaliser(t) for c, t in saisies.items()}), "/", en_attente=True)
                    if texte != _normaliser(original):
                        modifications[cle] = texte
            q.decision = Decision(accord, modifications)
            verdict = ("validée avec un email corrigé" if modifications else "validée") if accord else "refusée"
            self._derniere = f"Dernière décision : {verdict} à {datetime.now():%Hh%M}."
            q.tranchee.set()
            return 303, ""

    # --- pages ------------------------------------------------------------------------------
    def _fichiers_traces(self) -> dict[str, Path]:
        """Seuls fichiers lisibles : un nom recu du navigateur doit figurer dans cette liste."""
        if self.dossier_traces is None or not self.dossier_traces.is_dir():
            return {}
        return {p.name: p for p in self.dossier_traces.glob("*.jsonl") if p.is_file()}

    def _page(self, chemin: str) -> str | None:
        q = self._en_cours()
        attente = q is not None
        if chemin == "/":
            if q is not None:      # pas de rafraichissement : le conseiller lit ou corrige
                return pages.page("À valider", pages.question(q.action, q.details, q.jeton), "/", attente)
            return pages.page("En attente", pages.rien_a_valider(self._derniere), "/", rafraichir=3)
        if chemin == "/conversations":
            liste = self.etat.toutes() if self.etat else []
            return pages.page("Conversations", pages.conversations(liste), chemin, attente, rafraichir=5)
        if chemin.startswith("/conversations/"):
            conv = self.etat.get(unquote(chemin.removeprefix("/conversations/"))) if self.etat else None
            if conv is None:
                return None
            return pages.page("Conversation", pages.conversation(conv, set(self._fichiers_traces())),
                              "/conversations", attente, rafraichir=5)
        if chemin == "/traces":
            noms = sorted(self._fichiers_traces(), reverse=True)
            return pages.page("Traces", pages.traces(noms[:TRACES_AFFICHEES], len(noms)), chemin, attente, rafraichir=5)
        if chemin.startswith("/traces/"):
            nom = unquote(chemin.removeprefix("/traces/"))
            fichier = self._fichiers_traces().get(nom)
            if fichier is None:
                return None
            return pages.page("Trace", pages.trace(nom, pages.lire_trace(fichier)), "/traces", attente)
        return None

    def _gestionnaire(self) -> type[BaseHTTPRequestHandler]:
        web = self

        class Gestionnaire(BaseHTTPRequestHandler):
            def _hote_local(self) -> bool:
                if self.headers.get("Host") in (f"127.0.0.1:{web.port}", f"localhost:{web.port}"):
                    return True
                self.send_error(403)
                return False

            def _html(self, page: str, statut: int = 200) -> None:
                contenu = page.encode("utf-8", errors="replace")
                self.send_response(statut)
                self.send_header("Content-Type", "text/html; charset=utf-8")
                self.send_header("Content-Length", str(len(contenu)))
                self.send_header("Cache-Control", "no-store")
                self.send_header("Referrer-Policy", "no-referrer")
                self.send_header("Content-Security-Policy", "default-src 'none'; style-src 'unsafe-inline'; "
                                 "form-action 'self'; base-uri 'none'; frame-ancestors 'none'")
                self.end_headers()
                self.wfile.write(contenu)

            def do_GET(self) -> None:
                if not self._hote_local():
                    return
                page = web._page(urlsplit(self.path).path)
                if page is None:
                    self._html(pages.page("Introuvable", pages.message("Page introuvable", "Vérifiez l'adresse."), ""), 404)
                    return
                self._html(page)

            def do_POST(self) -> None:
                if not self._hote_local():
                    return
                try:
                    taille = int(self.headers.get("Content-Length") or 0)
                except ValueError:
                    taille = -1
                if not 0 <= taille <= TAILLE_MAX:
                    self.close_connection = True
                    self.send_error(413 if taille > 0 else 400)
                    return
                champs = {cle: v[0] for cle, v in parse_qs(
                    self.rfile.read(taille).decode("utf-8", errors="replace"), keep_blank_values=True).items()}
                decision = champs.get("decision")
                if decision not in ("oui", "non"):
                    self.send_error(400)
                    return
                statut, page = web._decider(champs.get("jeton", ""), decision == "oui", champs)
                if statut != 303:
                    self._html(page, statut)
                    return
                self.send_response(303)
                self.send_header("Location", "/")
                self.send_header("Content-Length", "0")
                self.end_headers()

            def log_message(self, *args) -> None:  # pas de bruit dans la console
                pass

        return Gestionnaire
