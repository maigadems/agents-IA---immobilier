"""Affichage de l'interface du conseiller : validation, conversations, traces.

Fonctions pures (donnees -> HTML), sans JavaScript. Tout texte venant d'un email, du modele ou
d'un fichier passe par `_e` (echappement) : il s'affiche comme du texte, jamais comme du HTML.
"""

from __future__ import annotations

import html
import json
from datetime import datetime
from pathlib import Path
from urllib.parse import quote

from agent.etat import Conversation
from agent.tools.regles import en_dakar
from agent.tools.validation import MODIFIABLES

JOURS = ["lundi", "mardi", "mercredi", "jeudi", "vendredi", "samedi", "dimanche"]
MOIS = ["janvier", "février", "mars", "avril", "mai", "juin", "juillet", "août", "septembre",
        "octobre", "novembre", "décembre"]

STYLE = """
:root{color-scheme:light dark;--fond:#f5f5f7;--carte:#fff;--encre:#1d1d1f;--doux:#6e6e73;--filet:rgba(0,0,0,.09);
--creux:#f5f5f7;--piste:rgba(118,118,128,.14);--curseur:#fff;--bleu:#0071e3;--lien:#0066cc;--verre:rgba(245,245,247,.76);
--verre-carte:rgba(255,255,255,.8);--vert:#1c7a36;--ambre:#9a5300;--rouge:#c9251a;
--ombre:0 1px 2px rgba(0,0,0,.04),0 8px 28px rgba(0,0,0,.05)}
@media (prefers-color-scheme:dark){:root{--fond:#000;--carte:#1c1c1e;--encre:#f5f5f7;--doux:#a1a1a6;
--filet:rgba(255,255,255,.12);--creux:#2c2c2e;--piste:rgba(118,118,128,.26);--curseur:#636366;--lien:#4aa3ff;
--verre:rgba(0,0,0,.7);--verre-carte:rgba(28,28,30,.8);--vert:#30d158;--ambre:#ffb340;--rouge:#ff6961;--ombre:none}}
*{box-sizing:border-box}
html{-webkit-text-size-adjust:100%;scrollbar-gutter:stable}
body{margin:0;min-height:100vh;background:var(--fond);color:var(--encre);-webkit-font-smoothing:antialiased;
font:17px/1.47 -apple-system,BlinkMacSystemFont,"SF Pro Text","Segoe UI Variable Text","Segoe UI",system-ui,sans-serif;letter-spacing:-.011em}
h1,h2,.titre{font-family:-apple-system,BlinkMacSystemFont,"SF Pro Display","Segoe UI Variable Display","Segoe UI",system-ui,sans-serif}
header{position:sticky;top:0;z-index:2;background:var(--verre);backdrop-filter:saturate(180%) blur(20px);
-webkit-backdrop-filter:saturate(180%) blur(20px)}
.barre{display:flex;align-items:center;justify-content:space-between;gap:1rem;max-width:780px;margin:0 auto;padding:.65rem 1.25rem}
.barre b{font-weight:600;font-size:1rem;letter-spacing:-.02em;white-space:nowrap}
nav{display:flex;background:var(--piste);border-radius:10px;padding:2px}
nav a{display:flex;align-items:center;gap:.4rem;padding:.28rem .9rem;border-radius:8px;font-size:.82rem;font-weight:500;
color:var(--encre);text-decoration:none;transition:background .2s}
nav a[aria-current]{background:var(--curseur);font-weight:600;box-shadow:0 1px 3px rgba(0,0,0,.14)}
.badge{min-width:1.15rem;padding:0 .32rem;border-radius:99px;background:#d70015;color:#fff;font-size:.7rem;font-weight:600;line-height:1.15rem;text-align:center}
main{max-width:780px;margin:0 auto;padding:2.6rem 1.25rem 4rem}
h1{font-size:2.15rem;font-weight:700;line-height:1.12;letter-spacing:-.026em;margin:0;text-wrap:balance;overflow-wrap:anywhere}
h2{font-size:1.2rem;font-weight:600;letter-spacing:-.018em;margin:2.2rem 0 .7rem}
.resume{color:var(--doux);margin:.5rem 0 1.6rem;max-width:66ch;text-wrap:pretty}h1+.carte{margin-top:1.5rem}
.retour{display:inline-block;margin:0 0 .7rem;font-size:.94rem}
a{color:var(--lien);text-decoration:none}main p a:hover,.retour:hover{text-decoration:underline}
.carte{background:var(--carte);border-radius:20px;box-shadow:var(--ombre);overflow:clip;margin:0 0 1.1rem}
.fiche{margin:0}.fiche>div{display:flex;align-items:baseline;justify-content:space-between;gap:1.5rem;margin:0 1.4rem;padding:.82rem 0;border-top:1px solid var(--filet)}
.fiche>div:first-child{border-top:0}
dt{color:var(--doux);flex:none}dd{margin:0;text-align:right;overflow-wrap:anywhere;min-width:0}
.lettre{padding:1.2rem 1.4rem 1.4rem}
.lettre label{display:block;font-size:.82rem;font-weight:600;color:var(--doux);margin:0 0 .65rem}
textarea{display:block;width:100%;font:inherit;letter-spacing:inherit;color:inherit;background:var(--creux);border:0;border-radius:14px;
padding:1.05rem 1.2rem;resize:vertical;field-sizing:content;min-height:9rem;transition:box-shadow .2s}
textarea:focus{outline:0;box-shadow:0 0 0 4px color-mix(in srgb,var(--bleu) 32%,transparent)}
.actions{position:sticky;bottom:0;display:flex;justify-content:flex-end;gap:.65rem;padding:.95rem 1.4rem;background:var(--verre-carte);
backdrop-filter:saturate(180%) blur(20px);-webkit-backdrop-filter:saturate(180%) blur(20px);border-top:1px solid var(--filet)}
button{font:inherit;font-weight:500;letter-spacing:inherit;border:0;border-radius:99px;padding:.6rem 1.55rem;cursor:pointer;
transition:filter .2s,transform .12s}
button:hover{filter:brightness(1.07)}button:active{transform:scale(.97)}
.oui{background:var(--bleu);color:#fff}.non{background:var(--piste);color:var(--rouge)}
:is(button,a,summary):focus-visible{outline:0;box-shadow:0 0 0 4px color-mix(in srgb,var(--bleu) 45%,transparent);border-radius:99px}
.alerte{display:block;background:color-mix(in srgb,var(--rouge) 11%,transparent);color:var(--rouge);border-radius:14px;padding:.75rem 1.1rem;margin:0 0 1.1rem;font-weight:500}
.vide{display:grid;justify-items:center;align-content:center;min-height:58vh;text-align:center}
.vide svg{width:68px;height:68px;margin-bottom:1.3rem;color:var(--vert)}.vide p{color:var(--doux);margin:.6rem 0 0;max-width:52ch;text-wrap:balance}
.vide .fin{font-size:.88rem;margin-top:1.4rem}
.liste{list-style:none;margin:0;padding:0}
.rang{display:flex;align-items:center;gap:1rem;padding:0 1.4rem;color:inherit;transition:background .15s}
.rang:hover{background:var(--creux)}a.rang:focus-visible{border-radius:0;box-shadow:inset 0 0 0 3px var(--bleu)}
.rang>.suite{flex:1;min-width:0;display:flex;align-items:center;gap:1rem;padding:.85rem 0;border-top:1px solid var(--filet)}
li:first-child .rang>.suite{border-top:0}
.rang .suite>div{flex:1;min-width:0}
.titre{display:block;font-weight:600;letter-spacing:-.015em;overflow-wrap:anywhere}
.note{color:var(--doux);font-size:.88rem;margin:.05rem 0 0;overflow-wrap:anywhere}
.rang:not(.avatar-non)::after{content:"";flex:none;width:7px;height:7px;border:solid var(--doux);border-width:1.6px 1.6px 0 0;transform:rotate(45deg);opacity:.55}
.avatar{flex:none;width:42px;height:42px;border-radius:50%;display:grid;place-items:center;font-size:.92rem;font-weight:600;color:#fff;
background:linear-gradient(#a5abb8,#858a97)}
.etat{display:inline-flex;align-items:center;gap:.45rem;font-size:.88rem;font-weight:500;white-space:nowrap}
.etat::before{content:"";width:8px;height:8px;border-radius:50%;background:currentColor}
.fait{color:var(--vert)}.attend{color:var(--ambre)}.humain{color:var(--rouge)}
.heure{color:var(--doux);font-size:.82rem;font-variant-numeric:tabular-nums;white-space:nowrap}
.frise{list-style:none;margin:0;padding:1.3rem 1.4rem .3rem}
.frise>li{position:relative;padding:0 0 1.35rem 1.7rem}
.frise>li::before{content:"";position:absolute;left:0;top:.48rem;width:10px;height:10px;border-radius:50%;background:var(--point,var(--bleu))}
.frise>li::after{content:"";position:absolute;left:4.5px;top:1.35rem;bottom:-.1rem;width:1px;background:var(--filet)}
.frise>li:last-child::after{display:none}
.frise>li.fait{--point:var(--vert)}.frise>li.humain{--point:var(--rouge)}.frise>li.neutre{--point:#98989d}
.frise>li:is(.fait,.humain,.neutre){color:inherit}
.ligne{display:flex;flex-wrap:wrap;align-items:baseline;justify-content:space-between;gap:0 1rem}.ligne>*{min-width:0}
.texte{white-space:pre-wrap;overflow-wrap:anywhere;margin:.2rem 0 0;color:var(--doux);font-size:.94rem}
details{margin-top:.3rem}summary{cursor:pointer;color:var(--lien);font-size:.88rem;width:fit-content;list-style:none}
summary::-webkit-details-marker{display:none}summary::after{content:"";display:inline-block;width:6px;height:6px;margin:0 0 .12em .5em;border:solid currentColor;
border-width:1.6px 1.6px 0 0;transform:rotate(45deg);transition:transform .2s}
details[open] summary::after{transform:rotate(135deg);margin-bottom:.28em}
pre{white-space:pre-wrap;overflow-wrap:anywhere;font:.82rem/1.55 ui-monospace,"SF Mono","Cascadia Code",Consolas,monospace;letter-spacing:0;
background:var(--creux);border-radius:12px;padding:.85rem 1rem;margin:.55rem 0 0}
@media (max-width:600px){body{font-size:16px}h1{font-size:1.75rem}main{padding-top:1.6rem}
.barre{flex-direction:column;gap:.5rem;padding:.55rem 1rem}nav{width:100%}nav a{flex:1;justify-content:center;padding:.3rem .3rem}
main{padding-left:1rem;padding-right:1rem}.actions button{flex:1}.rang{padding:0 1rem}.avatar{width:38px;height:38px}
.rang .suite{flex-wrap:wrap;gap:.1rem .8rem}.rang .suite>div{flex-basis:100%}}
@media (prefers-reduced-motion:reduce){*{transition:none!important}}
"""

PAGE = """<!doctype html>
<html lang="fr"><head><meta charset="utf-8">{refresh}
<meta name="viewport" content="width=device-width, initial-scale=1">
<title>{titre}</title><style>{style}</style></head>
<body><header><div class="barre"><b>Sama Kër</b><nav aria-label="Sections">{nav}</nav></div></header>
<main>{corps}</main></body></html>"""

COCHE = ('<svg viewBox="0 0 68 68" fill="none" stroke="currentColor" stroke-width="2.5" stroke-linecap="round" '
         'stroke-linejoin="round" aria-hidden="true"><circle cx="34" cy="34" r="31"/><path d="M22 35l8.5 8.5L47 26"/></svg>')

# cles des details -> libelles affiches (une cle inconnue s'affiche telle quelle)
LIBELLES = {
    "a": "Destinataire", "objet": "Objet", "bien": "Bien", "adresse": "Adresse",
    "conseiller": "Conseiller", "client": "Client", "debut": "Début", "fin": "Fin",
    "visite": "Visite", "ancien_debut": "Ancien horaire", "nouveau_debut": "Nouvel horaire",
}
DATES = {"debut", "fin", "ancien_debut", "nouveau_debut"}
LETTRES = {"texte": "Email à envoyer", "email_de_confirmation": "Email de confirmation"}
TITRES = {
    "Envoyer l'email au client": ("Envoyer cet email ?",
                                  "Rien ne part sans votre accord. Vous pouvez corriger le texte avant de valider."),
    "Creer la visite et envoyer la confirmation": (
        "Confirmer cette visite ?",
        "Votre accord inscrit la visite dans l'agenda et envoie l'email. Corriger le texte ne change "
        "pas l'horaire inscrit dans l'agenda."),
}
ETATS = {
    "brouillon_en_attente": ("Brouillon en attente", "attend"),
    "creneaux_proposes": ("Attend le choix du client", "attend"),
    "attente_precisions": ("Attend des précisions", "attend"),
    "visite_confirmee": ("Visite confirmée", "fait"),
    "transmis": ("Transmis à un conseiller", "humain"),
    "erreur": ("Erreur, nouvel essai prévu", "humain"),
}
TYPES_DE_TRACE = {
    "pipeline": "Demande du client", "confirmation": "Réponse du client", "erreur": "Erreur technique",
    "email": "Demande du client (boîte)", "demande": "Question posée à l'agent",
}


def _e(valeur: object) -> str:
    return html.escape(str(valeur))


def _json(valeur: object) -> str:
    return valeur if isinstance(valeur, str) else json.dumps(valeur, ensure_ascii=False, indent=2)


def date_lisible(valeur: str) -> str:
    try:
        moment = en_dakar(datetime.fromisoformat(valeur))
    except ValueError:
        return valeur
    return (f"{JOURS[moment.weekday()]} {moment.day} {MOIS[moment.month - 1]} {moment.year} "
            f"à {moment:%H}h{moment:%M}")


def _horodatage(valeur: str, secondes: bool = False) -> str:
    """Heure locale de la machine, telle qu'ecrite dans l'etat et les traces."""
    try:
        moment = datetime.fromisoformat(valeur)
    except ValueError:
        return valeur
    return f"{moment.day} {MOIS[moment.month - 1]}, {moment:%H:%M:%S}" if secondes else \
        f"{moment.day} {MOIS[moment.month - 1]}, {moment:%H:%M}"


def page(titre: str, corps: str, actif: str, en_attente: bool = False, rafraichir: int = 0) -> str:
    badge = '<span class="badge" aria-label="1 demande en attente">1</span>' if en_attente else ""
    liens = (("/", f"Validation{badge}"), ("/conversations", "Conversations"), ("/traces", "Traces"))
    nav = "".join(f'<a href="{url}"' + (' aria-current="page"' if url == actif else "") + f">{nom}</a>"
                  for url, nom in liens)
    return PAGE.format(titre=_e(f"{'(1) ' if en_attente else ''}{titre} - Sama Kër"), nav=nav, corps=corps, style=STYLE,
                       refresh=f'<meta http-equiv="refresh" content="{rafraichir}">' if rafraichir else "")


def message(titre: str, texte: str, lien: str = "", icone: str = "", fin: str = "") -> str:
    return (f'<section class="vide">{icone}<h1>{_e(titre)}</h1><p>{_e(texte)}</p>{lien}'
            + (f'<p class="fin">{_e(fin)}</p>' if fin else "") + "</section>")


def rien_a_valider(derniere: str) -> str:
    return message("Rien à valider", "La prochaine demande s'affichera ici toute seule.", icone=COCHE, fin=derniere)


def _fiche(champs: list[tuple[str, str]]) -> str:
    """Liste groupee libelle / valeur ; les valeurs sont deja echappees."""
    lignes = "".join(f"<div><dt>{_e(nom)}</dt><dd>{valeur}</dd></div>" for nom, valeur in champs)
    return f'<section class="carte"><dl class="fiche">{lignes}</dl></section>' if lignes else ""


# --- validation --------------------------------------------------------------------------------
def question(action: str, details: dict, jeton: str, erreur: str = "", saisies: dict | None = None) -> str:
    titre, resume = TITRES.get(action, (action, "Rien n'est écrit sans votre accord."))
    champs = [(LIBELLES.get(cle, cle), _e(date_lisible(v) if cle in DATES and isinstance(v, str) else _json(v)))
              for cle, v in details.items() if cle not in LETTRES and cle != "ecritures"]
    lettres = ""
    for cle, nom in LETTRES.items():
        if cle not in details:
            continue
        texte = (saisies or {}).get(cle, _json(details[cle]).strip())
        lignes = sum(1 + len(l) // 80 for l in texte.splitlines()) + 1
        verrou = "" if cle in MODIFIABLES else " readonly"
        # le saut de ligne apres <textarea> est retire par le navigateur
        lettres += (f'<div class="lettre"><label for="{cle}">{_e(nom)}</label>'
                    f'<textarea id="{cle}" name="{cle}" rows="{min(max(lignes, 5), 40)}"{verrou}>\n{_e(texte)}</textarea></div>')
    alerte = f'<p class="alerte" role="alert">{_e(erreur)}</p>' if erreur else ""
    return (f'<h1>{_e(titre)}</h1><p class="resume">{_e(resume)}</p>{alerte}{_fiche(champs)}'
            f'<form method="post" action="/" class="carte">{lettres}'
            f'<input type="hidden" name="jeton" value="{_e(jeton)}"><div class="actions">'
            '<button class="non" name="decision" value="non">Refuser</button>'
            '<button class="oui" name="decision" value="oui">Valider</button></div></form>')


# --- conversations ------------------------------------------------------------------------------
def _etat(conv: Conversation) -> str:
    nom, classe = ETATS.get(conv.etat, (conv.etat or "Nouveau", "attend"))
    return f'<span class="etat {classe}">{_e(nom)}</span>'


def _situation(conv: Conversation) -> str:
    if conv.visite_debut:
        return f"{conv.bien_id}, visite {date_lisible(conv.visite_debut)} avec {conv.conseiller}"
    if conv.bien_id and conv.creneaux:
        return f"{conv.bien_id}, {len(conv.creneaux)} créneau(x) proposé(s) avec {conv.conseiller}"
    return conv.bien_id or "Aucun bien retenu"


def _initiales(nom: str) -> str:
    mots = [m for m in nom.replace("@", " ").replace(".", " ").split() if m[0].isalnum()]
    return "".join(m[0] for m in mots[:2]).upper() or "?"


def conversations(liste: list[Conversation]) -> str:
    if not liste:
        return message("Aucune conversation", "Elles apparaîtront ici dès le premier email traité.")
    tri = sorted(liste, key=lambda c: c.historique[-1]["horodatage"] if c.historique else "", reverse=True)
    lignes = "".join(
        f'<li><a class="rang" href="/conversations/{quote(c.thread_id, safe="")}">'
        f'<span class="avatar" aria-hidden="true">{_e(_initiales(c.client_nom or c.client_email))}</span>'
        f'<span class="suite"><div><span class="titre">{_e(c.client_nom or c.client_email)}</span>'
        f'<p class="note">{_e(_situation(c))}</p>'
        f'<p class="note">{_e(_horodatage(c.historique[-1]["horodatage"])) if c.historique else ""}</p></div>'
        f"{_etat(c)}</span></a></li>"
        for c in tri)
    nombre = "1 client" if len(tri) == 1 else f"{len(tri)} clients"
    return (f'<h1>Conversations</h1><p class="resume">{nombre}, la plus récente en premier.</p>'
            f'<section class="carte"><ul class="liste">{lignes}</ul></section>')


def conversation(conv: Conversation, traces_presentes: set[str]) -> str:
    champs = [("État", _etat(conv)), ("Email", _e(conv.client_email)), ("Bien", _e(conv.bien_id or "Aucun")),
              ("Conseiller", _e(conv.conseiller or "Aucun"))]
    if conv.visite_debut:
        champs.append(("Visite", _e(date_lisible(conv.visite_debut))))
    if conv.creneaux:
        champs.append(("Créneaux proposés", "<br>".join(_e(date_lisible(c)) for c in conv.creneaux)))
    etapes = "".join(
        f'<li class="{ {"fait": "fait", "humain": "humain"}.get(ETATS.get(h["etat"], ("", ""))[1], "neutre") }">'
        f'<div class="ligne"><span class="titre">{_e(ETATS.get(h["etat"], (h["etat"], ""))[0])}</span>'
        f'<span class="heure">{_e(_horodatage(h["horodatage"]))}</span></div>'
        f'<p class="note">{_e(h["note"])}</p></li>' for h in conv.historique)
    liens = "".join(_lien_trace(nom) for nom in conv.traces if nom in traces_presentes)
    return (f'<a class="retour" href="/conversations">‹ Conversations</a>'
            f'<h1>{_e(conv.client_nom or conv.client_email)}</h1>{_fiche(champs)}'
            f'<h2>Étapes</h2><section class="carte"><ol class="frise">{etapes}</ol></section>'
            + (f'<h2>Traces</h2><section class="carte"><ul class="liste">{liens}</ul></section>' if liens else ""))


# --- traces ------------------------------------------------------------------------------------
def _titre_trace(nom: str) -> tuple[str, str]:
    """Nom de fichier AAAAMMJJ-HHMMSS-libelle-id.jsonl -> (titre, moment)."""
    parties = nom.removesuffix(".jsonl").split("-")
    libelle = "-".join(parties[2:-1]) if len(parties) >= 4 else nom
    try:
        quand = _horodatage(datetime.strptime("-".join(parties[:2]), "%Y%m%d-%H%M%S").isoformat(), secondes=True)
    except ValueError:
        quand = ""
    return TYPES_DE_TRACE.get(libelle, libelle), quand


def _lien_trace(nom: str) -> str:
    titre, quand = _titre_trace(nom)
    return (f'<li><a class="rang" href="/traces/{quote(nom, safe="")}"><span class="suite">'
            f'<div><span class="titre">{_e(titre)}</span></div><span class="heure">{_e(quand)}</span></span></a></li>')


def traces(noms: list[str], total: int) -> str:
    if not noms:
        return message("Aucune trace", "Chaque traitement en produira une.")
    lignes = "".join(_lien_trace(n) for n in noms)
    suite = f"Les {len(noms)} plus récentes sur {total}." if total > len(noms) else f"{total} au total."
    return (f'<h1>Traces</h1><p class="resume">{suite}</p>'
            f'<section class="carte"><ul class="liste">{lignes}</ul></section>')


def lire_trace(chemin: Path) -> list[dict]:
    """Evenements d'une trace ; une ligne en cours d'ecriture ou abimee est ignoree."""
    evenements = []
    for ligne in chemin.read_text(encoding="utf-8", errors="replace").splitlines():
        try:
            e = json.loads(ligne)
        except json.JSONDecodeError:
            continue
        if isinstance(e, dict):
            evenements.append(e)
    return evenements


def _bloc(resume: str, contenu: object, ouvert: bool = False) -> str:
    return f"<details{' open' if ouvert else ''}><summary>{_e(resume)}</summary><pre>{_e(_json(contenu))}</pre></details>"


def _evenement(e: dict) -> tuple[str, str]:
    """Titre et detail (HTML deja echappe) d'un evenement."""
    t = e.get("type", "?")
    if t == "demande":
        return "Demande reçue", _bloc("Voir le texte transmis au modèle", e.get("texte", ""))
    if t == "appel_outil":
        return f"Appel de l'outil {e.get('outil')}", _bloc("Arguments", e.get("arguments", {}), ouvert=True)
    if t == "resultat_outil":
        return f"Résultat de {e.get('outil')}", _bloc("Voir le résultat", e.get("resultat"))
    if t == "erreur_outil":
        return f"Erreur de {e.get('outil')}", _bloc("Message", e.get("erreur"), ouvert=True)
    if t == "interpretation":
        choix = e.get("statut") or e.get("intention") or "?"
        quand = f" : {date_lisible(e['creneau'])}" if isinstance(e.get("creneau"), str) else ""
        return f"Réponse du client lue par le {e.get('source')}", f'<p class="texte">{_e(choix + quand)}</p>'
    if t == "validation":
        verdict = "accord" if e.get("accord") else "refus"
        origine = f", couvert par « {e['couvert_par']} »" if e.get("couvert_par") else ""
        corrige = _bloc("Texte corrigé par le conseiller", "\n\n".join(map(str, e["modifications"].values())), ouvert=True) \
            if isinstance(e.get("modifications"), dict) else ""
        return f"Validation du conseiller : {verdict}", (
            f'<p class="texte">{_e(str(e.get("action", "")) + origine)}</p>{corrige}'
            + _bloc("Ce qui a été présenté", e.get("details", {})))
    if t == "reponse":
        return "Réponse du modèle", f'<p class="texte">{_e(e.get("texte", ""))}</p>'
    if t == "usage":
        return "Consommation", (f'<p class="texte">{_e(e.get("appels_outils", 0))} appel(s) d\'outils, '
                                f'{_e(e.get("tokens_entree", 0))} tokens en entrée, {_e(e.get("tokens_sortie", 0))} en sortie, '
                                f'{_e(e.get("duree_s", 0))} s</p>')
    if t == "erreur":
        return "Erreur", f'<p class="texte">{_e(e.get("message", ""))}</p>'
    return str(t), _bloc("Détail", e)


def trace(nom: str, evenements: list[dict]) -> str:
    titre_page, quand = _titre_trace(nom)
    lignes = ""
    for e in evenements:
        titre, detail = _evenement(e)
        t = e.get("type")
        classe = "humain" if t in ("erreur", "erreur_outil") or (t == "validation" and not e.get("accord")) else \
            "fait" if t == "validation" else "neutre" if t in ("resultat_outil", "usage", "demande") else ""
        lignes += (f'<li class="{classe}"><div class="ligne"><span class="titre">{_e(titre)}</span>'
                   f'<span class="heure">{_e(_horodatage(str(e.get("horodatage", "")), secondes=True))}</span></div>{detail}</li>')
    return (f'<a class="retour" href="/traces">‹ Traces</a><h1>{_e(titre_page)}</h1>'
            f'<p class="resume">{_e(quand)} · {_e(nom)}</p><section class="carte"><ol class="frise">{lignes}</ol></section>')
