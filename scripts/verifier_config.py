"""Verifie que tout est pret pour faire tourner l'agent, etape par etape.

    python scripts/verifier_config.py            # modele, catalogue, serveur MCP, Google
    python scripts/verifier_config.py --sans-google

N'affiche jamais de secret : seulement OK / A FAIRE et la marche a suivre.
"""

from __future__ import annotations

import argparse
import asyncio
import os
import sys
from pathlib import Path

RACINE = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(RACINE))

OK, KO = "OK     ", "A FAIRE"
resultats: list[bool] = []


def etape(nom: str, reussi: bool, conseil: str = "") -> bool:
    resultats.append(reussi)
    print(f"[{OK if reussi else KO}] {nom}" + ("" if reussi or not conseil else f"\n           -> {conseil}"))
    return reussi


def verifier_env() -> bool:
    return etape(".env present", (RACINE / ".env").exists(), "copier .env.example en .env")


def verifier_modele() -> None:
    from pydantic_ai import Agent
    from agent.config import Config
    from agent.modele import construire_modele

    config = Config()
    if config.fournisseur == "openai_compatible" and (not config.api_key or config.api_key == "changeme"):
        etape(f"cle d'API du modele ({config.base_url})", False,
              "renseigner MODEL_API_KEY dans .env (ex. cle Groq : https://console.groq.com/keys)")
        return
    try:
        Agent(construire_modele(config)).run_sync("Reponds seulement : OK")
        etape(f"modele {config.modele} via {config.fournisseur} repond", True)
    except Exception as exc:  # cle invalide, modele inconnu, reseau...
        etape(f"modele {config.modele} via {config.fournisseur}", False,
              f"{type(exc).__name__}: {str(exc)[:160]}")


def verifier_catalogue() -> None:
    from mcp_server.catalogue import DB_DEFAUT, creer

    db = Path(os.getenv("CATALOGUE_DB_PATH", DB_DEFAUT))
    db = db if db.is_absolute() else RACINE / db
    if not db.exists():
        creer(db)
    etape(f"base du catalogue ({db.relative_to(RACINE) if db.is_relative_to(RACINE) else db})", db.exists())


def verifier_mcp() -> None:
    from fastmcp import Client
    from agent.catalogue_mcp import transport_catalogue
    from agent.config import Config

    async def appel():
        async with Client(transport_catalogue(Config())) as client:
            return await client.call_tool("detail_bien", {"bien_id": "SK-001"})
    try:
        fiche = asyncio.run(appel()).data
        etape(f"serveur MCP du catalogue ({Config().mcp_catalogue}) : SK-001 = {fiche['quartier']}", True)
    except Exception as exc:
        etape("serveur MCP du catalogue", False, f"{type(exc).__name__}: {str(exc)[:160]}")


def verifier_google() -> None:
    from agent.config import Config  # noqa: F401  (charge .env)

    credentials = RACINE / os.getenv("GOOGLE_CREDENTIALS_FILE", "credentials.json")
    if not etape("credentials.json (client OAuth du compte de test)", credentials.exists(),
                 "README > Acces Google, etapes 1 a 3, puis enregistrer le fichier a la racine"):
        return
    ids = [os.getenv(f"CALENDAR_ID_CONSEILLER_{i}", "") for i in (1, 2, 3)]
    if not etape("agendas des 3 conseillers dans .env", all(i and "changeme" not in i for i in ids),
                 "python scripts/creer_agendas.py, puis copier les 3 lignes affichees dans .env"):
        return
    try:
        from agent.tools.google_auth import service_calendar, service_gmail
        from datetime import datetime, timedelta, timezone
        # meme acces que l'agent (scope calendar.freebusy) : lire les plages occupees
        debut = datetime.now(timezone.utc)
        reponse = service_calendar().freebusy().query(body={
            "timeMin": debut.isoformat(), "timeMax": (debut + timedelta(days=1)).isoformat(),
            "items": [{"id": i} for i in ids]}).execute()
        erreurs = {i: c["errors"] for i, c in reponse.get("calendars", {}).items() if c.get("errors")}
        if not etape("Google Calendar : les 3 agendas sont lisibles", not erreurs and len(reponse.get("calendars", {})) == 3,
                     f"agendas en erreur : {list(erreurs)} (relancer scripts/creer_agendas.py avec le compte de test)"):
            return
        profil = service_gmail().users().getProfile(userId="me").execute()
        etape(f"Gmail : boite accessible ({profil.get('messagesTotal', '?')} messages)", True)
    except Exception as exc:
        etape("acces Google", False, f"{type(exc).__name__}: {str(exc)[:160]} "
              "(supprimer token.json et relancer pour refaire le consentement)")


def main() -> int:
    for flux in (sys.stdout, sys.stderr):
        if hasattr(flux, "reconfigure"):
            flux.reconfigure(encoding="utf-8")
    parser = argparse.ArgumentParser()
    parser.add_argument("--sans-google", action="store_true")
    args = parser.parse_args()

    if verifier_env():
        verifier_catalogue()
        verifier_mcp()
        verifier_modele()
        if not args.sans_google:
            verifier_google()
    print(f"\n{sum(resultats)}/{len(resultats)} verifications reussies.")
    return 0 if all(resultats) else 1


if __name__ == "__main__":
    sys.exit(main())
