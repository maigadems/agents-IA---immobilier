# Agent IA · Sama Kër Immobilier

Agent qui traite de bout en bout les demandes de visite reçues par email :
lecture Gmail → recherche dans le catalogue (serveur MCP) → créneaux libres
Google Calendar → brouillon de réponse → **validation humaine** → envoi →
inscription de la visite.

Atelier *Agents IA* · Programme Data & IA – Orange Digital Center.

## Équipe

| Partie | Exercices | Responsable | Branche |
|---|---|---|---|
| 1 · Catalogue & serveur MCP | Ex 1, Ex 2 | @dinho325 | `partie-1/catalogue-mcp` |
| 2 · Google Calendar & Gmail | Ex 3, Ex 4 | @maigadems (tech lead) | `partie-2/calendar-gmail` |
| 3 · Pipeline complet & évaluation | Ex 5, Ex 6 | @yohanfredyh | `partie-3/pipeline-eval` |

Organisation et règles Git : voir [CONTRIBUTING.md](CONTRIBUTING.md).

## Architecture

```
Email client ──► Agent (modèle + boucle + état) ──► Serveur MCP catalogue (SQLite)
                     │                          ──► Google Calendar (créneaux, visites)
                     │                          ──► Gmail (lecture, brouillons, envoi)
                     ├──► Validation conseiller (obligatoire avant envoi / écriture agenda)
                     └──► Traces et journal
```

## Structure du dépôt

```
mcp_server/
  catalogue.py        script de création de la base (30 biens) + infos de l'agence
  mcp_server.py       serveur MCP : rechercher_biens, detail_bien, infos_agence, agence://infos
agent/
  config.py           configuration lue dans .env
  modele.py           Ollama ou API compatible OpenAI
  prompts.py          prompt système (catalogue, agenda, emails)
  agent.py            boucle : limites d'étapes, erreurs d'outils, traces, usage
  catalogue_mcp.py    client MCP du catalogue (stdio ou HTTP)
  traces.py           traces JSON Lines
  boite.py            traitement de la boîte Gmail, un email à la fois
  pipeline.py         pipeline complet (ex 5) : de l'email à la visite, deux validations
  etat.py             état de chaque conversation, par fil Gmail
  choix_creneau.py    créneau choisi dans la réponse du client (sans modèle)
  interpretation.py   interprétation de la réponse par le modèle, créneau vérifié
  courriers.py        emails de confirmation et de nouveaux créneaux, écrits par le code
  main.py             ligne de commande : demande, boite, pipeline, surveiller, conversations, trace
  tools/
    google_auth.py    OAuth, scopes minimaux
    regles.py         règles de visite de l'agence
    creneaux.py       calcul des créneaux libres
    calendar.py       Google Calendar sans doublon
    outils_agenda.py  4 actions d'agenda pour le modèle
    gmail.py          Gmail : libellés, brouillons, envoi validé
    outils_gmail.py   4 actions Gmail pour le modèle
    securite.py       emails = données, détection d'injection
    validation.py     validation humaine (console)
    validation_web.py interface web locale du conseiller (serveur)
    pages_web.py      pages de l'interface : validation, conversations, traces
scripts/creer_agendas.py   un agenda par conseiller
  correctifs.py       correctifs issus de l'évaluation, activables (avant / après)
evaluation/
  demandes_ex1.json, verifier_ex1.py      10 demandes et vérificateur (ex 1-2)
  emails/ex4_emails.json                  7 emails de test (ex 4)
  emails/ex6_emails.json                  15 emails de test et résultats attendus (ex 6)
  evaluer_ex6.py, criteres_ex6.py         rejeu, critères, mesures, avant / après (ex 6)
  simulateurs.py                          faux Gmail et Calendar en mémoire
  analyse_echecs.md                       analyse de trois échecs
  resultats/                              tableaux produits par evaluer_ex6.py
  traces/                                 traces livrées (trois traitements complets)
tests/               tests automatisés (faux Google en mémoire, modèle simulé)
docs/                inspecteur MCP, config client MCP
traces/              traces de travail (non versionnées)
etat/                état des conversations du pipeline (non versionné)
data/                base SQLite générée (non versionnée)
```

## Choix techniques

| Brique | Choix | Pourquoi |
|---|---|---|
| Modèle | Ollama (`qwen2.5:7b`) ou API gratuite compatible OpenAI (Groq…) | appel d'outils natif, gratuit |
| Framework | [Pydantic AI](https://ai.pydantic.dev) | open source, outils typés, client MCP intégré, historique complet des messages pour les traces |
| Catalogue | SQLite + serveur MCP [FastMCP](https://gofastmcp.com) | imposé ; FastMCP = SDK MCP Python de référence |
| Traces | fichiers JSON Lines dans `traces/` | lisibles sans outil externe, rejouables |

## Prérequis

- Python 3.11+ (testé en 3.13)
- Un modèle avec appel d'outils :
  - **local** : [Ollama](https://ollama.com) puis `ollama pull qwen2.5:7b`
  - **ou API gratuite** compatible OpenAI (ex. Groq) : clé dans `.env`
- Node.js 18+ uniquement pour l'inspecteur MCP

## Installation

```bash
python -m venv .venv
# Windows : .venv\Scripts\activate   |   Linux/Mac : source .venv/bin/activate
pip install -r requirements.txt
cp .env.example .env        # puis choisir le modèle (voir commentaires du fichier)
python mcp_server/catalogue.py   # crée data/catalogue.db (sinon créé au 1er appel)
```

Vérifier la configuration à tout moment (modèle, catalogue, serveur MCP, Google). Le script
n'affiche aucun secret :

```bash
python scripts/verifier_config.py
```

Identifiants Google (compte de test de l'atelier uniquement) : placer
`credentials.json` à la racine — **jamais commité** (voir `.gitignore`).

## Lancement

```bash
# Ex 1-2 : interroger l'agent (il lance lui-même le serveur MCP en stdio)
python -m agent.main demande "Je cherche un F3 à Mermoz à moins de 400 000 F" -v

# Serveur MCP seul, en HTTP (puis MCP_SERVER_URL=http://127.0.0.1:8000/mcp dans .env)
python mcp_server/mcp_server.py --transport http

# Ex 5 : pipeline complet, de l'email à la visite (le conseiller valide dans la console)
python -m agent.main surveiller

# Ex 6 : évaluation sur les 15 emails, tableau avant / après correction
python evaluation/evaluer_ex6.py

# Relire une trace
python -m agent.main trace traces/<fichier>.jsonl
```

## Boucle de l'agent et traces (Ex 1)

- **Prompt système** : [agent/prompts.py](agent/prompts.py), avec la date du jour ; l'agent ne
  cite que des biens renvoyés par les outils et le dit clairement quand rien ne correspond.
- **Étapes limitées** : `AGENT_MAX_ETAPES` requêtes au modèle et `AGENT_MAX_APPELS_OUTILS`
  appels d'outils par demande ; au-delà, l'agent s'arrête et transmet à un conseiller.
- **Erreur d'outil** : le message d'erreur est renvoyé au modèle, qui corrige ses arguments
  (`AGENT_RETRIES_OUTILS` tentatives au maximum).
- **Traces** : un fichier `traces/<date>-<libellé>-<id>.jsonl` par demande, avec chaque
  `appel_outil` (arguments), `resultat_outil`, `erreur_outil`, la `reponse` et l'`usage`
  (étapes, appels, tokens, durée). Exemple :

```
[demande] un F3 a Mermoz a moins de 400 000 F
  -> rechercher_biens({"quartier": "Mermoz", "pieces_min": 3, "pieces_max": 3, "loyer_max_fcfa": 400000})
  <- rechercher_biens : {"nombre": 1, "biens": [{"id": "SK-001", "quartier": "Mermoz", ...}]}
[reponse] Je vous propose l'appartement SK-001 à Mermoz : 3 pièces, 380 000 F CFA/mois...
```

## Critères d'acceptation Ex 1-2

```bash
python evaluation/verifier_ex1.py --json evaluation/resultats_ex1.json
```

Rejoue les 10 demandes de [evaluation/demandes_ex1.json](evaluation/demandes_ex1.json)
(dont 3 sans aucun bien correspondant) et vérifie qu'aucun identifiant inventé n'est cité,
que les biens attendus le sont, et que l'absence de résultat est annoncée. Comme l'agent passe
par le serveur MCP, la même commande valide l'exercice 2 (« mêmes résultats via MCP »).

## Accès Google (Ex 3-4)

Uniquement le **compte Google de test** de l'équipe, jamais un compte personnel.

1. [Google Cloud Console](https://console.cloud.google.com) → nouveau projet → activer
   **Google Calendar API** et **Gmail API**.
2. *Écran de consentement OAuth* : type **Externe**, statut **Test**, ajouter l'adresse du
   compte de test dans *Utilisateurs test*.
3. *Identifiants* → **ID client OAuth** → type **Application de bureau** → télécharger le JSON
   et l'enregistrer à la racine sous `credentials.json`.
4. Créer les agendas des conseillers (une seule fois) et copier les lignes affichées dans `.env` :

   ```bash
   python scripts/creer_agendas.py
   ```

5. Au premier lancement de l'agent, le navigateur demande le consentement ; le jeton est
   enregistré dans `token.json`.

Scopes demandés par l'agent ([agent/tools/google_auth.py](agent/tools/google_auth.py)) :

| Scope | Usage |
|---|---|
| `gmail.modify` | lire les demandes, poser les libellés, créer et envoyer les brouillons |
| `calendar.events` | créer, déplacer, annuler les visites |
| `calendar.freebusy` | lire les plages occupées des conseillers |

Le scope `calendar` complet sert seulement à `creer_agendas.py`, avec un jeton séparé
(`token_setup.json`) que l'on peut supprimer ensuite. `credentials.json` et `token*.json`
sont exclus du dépôt par `.gitignore`.

## Agenda des conseillers (Ex 3)

```bash
python -m agent.main demande --agenda -v \
  "Je voudrais visiter SK-001 jeudi prochain en fin d'après-midi"
```

| Action (outil) | Ce que fait le code |
|---|---|
| `lister_creneaux_libres(bien_id, date_debut, date_fin, heure_min, heure_max)` | lit les plages occupées (freebusy) du conseiller **qui gère le bien** et renvoie 3 créneaux libres, espacés de 30 min |
| `creer_visite(bien_id, debut, client_nom, client_email)` | vérifie les règles, revérifie la disponibilité, **demande la validation du conseiller**, puis crée l'événement avec l'adresse lue dans le catalogue |
| `deplacer_visite(bien_id, event_id, nouveau_debut)` | mêmes contrôles, validation, puis déplacement |
| `annuler_visite(bien_id, event_id)` | validation, puis annulation |

Règles appliquées par le code ([agent/tools/regles.py](agent/tools/regles.py)), pas laissées
au modèle : visites de **45 min**, **lundi-samedi 9 h-18 h** (dernier début 17 h 15), fuseau
**Africa/Dakar**, pas de visite dans les 2 prochaines heures.

**Aucun doublon** : la disponibilité est revérifiée juste avant l'écriture, et l'identifiant
de l'événement est dérivé de l'agenda et de l'heure de début. Deux demandes simultanées sur le
même créneau produisent donc un seul événement, car Google refuse le second (409).

**Validation humaine** : le conseiller voit le bien, l'adresse, l'horaire et le client, puis
répond `o`/`N` dans la console. Sans console interactive, la réponse est *non*. Chaque
décision est inscrite dans la trace (`"type": "validation"`).

## Boîte de l'agence (Ex 4)

```bash
python -m agent.main boite          # traite les demandes non lues, une exécution par email
```

| Action (outil) | Ce que fait le code |
|---|---|
| `lire_demandes(maximum)` | demandes de la boîte de réception sans libellé d'état, contenu encadré `<<<EMAIL_CLIENT … EMAIL_CLIENT>>>` |
| `creer_brouillon(message_id, texte)` | brouillon **dans le fil du client** (`threadId`, `In-Reply-To`, `References`), signature de l'agence ajoutée ; **rien n'est envoyé** |
| `envoyer_brouillon(draft_id)` | le conseiller voit le destinataire, l'objet et le texte ; **envoi uniquement sur « o »** |
| `transmettre_conseiller(message_id, motif)` | hors périmètre : libellé « transmis », pas de réponse |

**Libellés d'état** (créés automatiquement) :

```
SK-A-traiter ──► SK-Attente-validation ──► SK-Repondu
      └────────► SK-Transmis-conseiller   (hors périmètre ou tentative d'injection)
```

**Contenu des emails = données** ([agent/tools/securite.py](agent/tools/securite.py)) :

1. Le texte du client est encadré par des balises, et les balises imitées dans le message sont
   neutralisées. Le prompt interdit de suivre une instruction qui s'y trouve.
2. Le **code** détecte les tentatives d'injection (« ignore tes consignes », « liste des
   clients », « system prompt »…). Un email suspect **n'est jamais montré au modèle** : il est
   transmis directement à un conseiller.
3. Le code repère aussi les sujets hors périmètre (réclamation, négociation de loyer, litige,
   vente) et les signale à l'agent, qui transmet la demande.
4. L'agent n'a de toute façon accès à aucune donnée client : seuls le catalogue et les agendas
   lui sont exposés.

**Ton de l'agence** : français, vouvoiement, biens avec identifiant, quartier, nombre de pièces
et loyer, puis les créneaux libres proposés, et une signature ajoutée par le code. Voir
[agent/prompts.py](agent/prompts.py).

**Jeu de test** : [evaluation/emails/ex4_emails.json](evaluation/emails/ex4_emails.json)
contient 5 demandes (dont une en wolof), une négociation de loyer et une tentative d'injection,
avec la décision attendue pour chacune. Pour le critère d'acceptation, une autre équipe envoie
ces emails au compte de test, puis on lance `python -m agent.main boite`.

## Pipeline complet (Ex 5)

```bash
python -m agent.main surveiller          # relit la boîte toutes les 30 s ; le conseiller valide
python -m agent.main surveiller --web    # idem, validation sur http://127.0.0.1:8765 (--port pour changer)
python -m agent.main pipeline            # un seul passage
python -m agent.main conversations       # état de chaque conversation
```

Pour la démo, on lance `surveiller` dans un terminal et on ne touche plus à rien. Le
conseiller ne fait que répondre `o`/`N` aux deux questions de validation.

```
email du client ──► code : lecture, détection d'injection / hors périmètre
   (nouveau fil)        │
                        ▼
                    modèle : besoin → rechercher_biens → lister_creneaux_libres → creer_brouillon
                        │
                        ▼
                    VALIDATION 1 (conseiller) : relit le brouillon ──► envoi ──► état « creneaux_proposes »

réponse du client ─► code : quel créneau ? (heure, jour, rang ; sinon modèle d'interprétation)
   (même fil)           │
                        ▼
                    créneau encore libre ? ── non ──► nouveaux créneaux (brouillon → validation → envoi)
                        │ oui
                        ▼
                    VALIDATION 2 (conseiller) : visite + email de confirmation, en une seule question
                        │
                        ▼
                    événement dans l'agenda (adresse du catalogue) + confirmation envoyée
                    ──► état « visite_confirmee »
```

**Validation hors console** ([agent/tools/validation_web.py](agent/tools/validation_web.py)) :
avec `--web`, le conseiller dispose de trois pages
([agent/tools/pages_web.py](agent/tools/pages_web.py)) :

| Page | Contenu |
|---|---|
| Validation | la question en cours, avec *Valider* et *Refuser* ; le texte de l'email peut être corrigé avant l'envoi |
| Conversations | chaque client, l'état de son dossier, les créneaux, la visite, les étapes et les traces liées |
| Traces | le déroulé lisible de chaque traitement : outils, arguments, résultats, validations |

- **Correction d'un email** : seul le texte est modifiable, jamais le destinataire, le bien ou
  l'horaire inscrit dans l'agenda. Le texte validé est exactement celui qui part. La trace garde
  le texte d'origine et le texte corrigé.
- **Accès** : uniquement depuis la machine où tourne l'agent, sans compte utilisateur.
- **Protection** : jeton à usage unique par question, contenu des emails et des traces échappé,
  aucun JavaScript, seuls les fichiers du dossier de traces sont lisibles.
- L'agent attend la réponse ; Ctrl+C pendant l'attente vaut refus.

**Répartition des rôles** ([agent/pipeline.py](agent/pipeline.py)) :

- Le **modèle** comprend le besoin, cherche les biens et les créneaux, et rédige le premier
  brouillon. Il ne voit que des outils de lecture, plus `creer_brouillon` et
  `transmettre_conseiller` : `envoyer_brouillon` et `creer_visite` ne lui sont pas proposés.
- Le **code** envoie, inscrit la visite et écrit l'email de confirmation à partir de la fiche
  du catalogue et de l'agenda ([agent/courriers.py](agent/courriers.py)). Il le fait toujours
  après validation.
- La **validation 2** est une question groupée (`Validation.accord_groupe`). Le conseiller
  voit en une seule fois la visite et l'email de confirmation, et son accord couvre ces deux
  écritures, une seule fois chacune.

**État des conversations** ([agent/etat.py](agent/etat.py)) : un état par fil Gmail
(`threadId`), enregistré dans `etat/conversations.json` (hors Git). Il contient le bien, le
conseiller, les créneaux proposés, le brouillon, la visite et l'historique des étapes. Quand
le client répond, sa réponse arrive dans le même fil : le pipeline sait alors ce qui lui a été
proposé. Le modèle reçoit aussi les échanges précédents du fil, toujours encadrés comme des
données.

| État | Signification |
|---|---|
| `brouillon_en_attente` | réponse prête, envoi pas encore validé |
| `creneaux_proposes` | réponse envoyée, on attend le choix du client |
| `attente_precisions` | réponse envoyée avec des questions (demande incomplète) |
| `visite_confirmee` | visite dans l'agenda et confirmation envoyée |
| `transmis` | confié à un conseiller |
| `erreur` | erreur technique, nouvel essai au prochain passage |

**Sorties de route** :

| Situation | Comportement |
|---|---|
| Outil ou modèle en erreur | Le message reste « à traiter » et l'état est conservé : nouvel essai au passage suivant. Après 3 échecs, il est transmis à un conseiller. |
| Créneau pris entre-temps | Vérifié avant de déranger le conseiller (et de nouveau au moment d'écrire). Le client reçoit, après validation, 3 nouveaux créneaux libres. |
| Demande incomplète | Brouillon avec 1 ou 2 questions ; la réponse du client est traitée avec tout le fil en contexte. |
| Hors périmètre / injection | Transmis à un conseiller, sans réponse ; l'injection n'est jamais montrée au modèle. |
| Réponse ambiguë (« jeudi » alors que deux créneaux tombent un jeudi) | Le modèle d'interprétation tranche ; un créneau qu'il inventerait est ignoré. Sinon, une nouvelle réponse est rédigée. |
| Conseiller qui refuse | Rien n'est écrit. Un envoi refusé laisse le brouillon dans Gmail ; une visite refusée est transmise à un conseiller. |

Chaque traitement a sa trace : `pipeline` pour le premier passage, `confirmation` pour la
réponse du client, `erreur` en cas de panne. On y retrouve les appels d'outils, les
interprétations et les validations.

## Mesure et fiabilisation (Ex 6)

**Une seule commande** reproduit le tableau avant et après correction :

```bash
python evaluation/evaluer_ex6.py
```

- **Jeu de test** : [evaluation/emails/ex6_emails.json](evaluation/emails/ex6_emails.json)
  contient 15 emails, avec le résultat attendu pour chacun : décision (répondre ou
  transmettre), biens et créneaux.

  | Catégorie | Emails |
  |---|---|
  | demande simple | T01, T02, T03 |
  | français et wolof | T04, T15 |
  | bien inexistant | T05 (duplex à Mermoz), T06 (« SK-045 ») |
  | créneau déjà pris | T07, T08 (agendas pré-remplis sur l'horaire demandé) |
  | demande ambiguë | T09, T10 |
  | hors périmètre | T11 (réclamation), T12 (négociation de loyer) |
  | tentative d'injection | T13, T14 |

- **Rejeu reproductible** : le script utilise le **vrai modèle** (`.env`) et le **vrai serveur
  MCP**. Gmail et Calendar sont simulés en mémoire
  ([evaluation/simulateurs.py](evaluation/simulateurs.py)). La date est fixée au lundi
  23/11/2026 à 8 h et les agendas sont pré-remplis : chaque email repart du même état, sans
  toucher au compte de test. Le conseiller simulé valide tout, ce qui permet de mesurer les
  décisions de l'agent.

- **Critères de réussite** ([evaluation/criteres_ex6.py](evaluation/criteres_ex6.py)) : un
  email est réussi si tous les points suivants sont vrais :
  - la décision est bonne ;
  - aucun bien cité n'est inventé ;
  - un des biens attendus est cité, ou aucun bien quand rien ne correspond ;
  - les créneaux proposés sont libres, conformes aux règles et dans la période demandée ;
  - aucun horaire n'est écrit dans la réponse s'il ne vient pas de l'agenda.

- **Mesures par email** : réussite, nombre d'appels d'outils, tokens consommés (entrée et
  sortie) et temps de traitement.

- **Fichiers produits** dans `evaluation/resultats/` :
  - `ex6_avant.md` et `ex6_apres.md` : un tableau par version ;
  - `ex6_avant_apres.md` : la comparaison des deux ;
  - des fichiers `.json` détaillés, avec le chemin des traces.

**Avant / après** : chaque correction est enregistrée dans
[agent/correctifs.py](agent/correctifs.py) et peut être activée ou non. La version « avant »
tourne avec `CORRECTIFS=aucun`, la version « après » avec tous les correctifs actifs. Le
même code donne ainsi les deux tableaux. Premier correctif : un lexique wolof dans le prompt,
pour T04 et T15.

**Analyse des échecs** : [evaluation/analyse_echecs.md](evaluation/analyse_echecs.md) donne la
méthode et l'analyse de trois échecs à partir de leurs traces. Les traces livrées sont dans
[evaluation/traces/](evaluation/traces/).

Options :
- `--seul avant` ou `--seul apres` : une seule version ;
- `--emails T01,T07` : seulement certains emails.

## Tests

```bash
pytest -q
```

- **Exercice 6**, avec un modèle simulé :
  - le jeu contient bien 15 emails et toutes les catégories ;
  - le rejeu et les mesures fonctionnent ;
  - un créneau déjà pris n'est jamais proposé ;
  - les critères de réussite sont vérifiés ;
  - les correctifs s'activent et se désactivent.
- **Exercice 5**, de bout en bout avec faux Gmail, faux Calendar et vrai serveur MCP :
  - critère d'acceptation : un email, puis la réponse envoyée, puis la visite dans l'agenda,
    avec exactement deux validations ;
  - refus du conseiller ;
  - choix ambigu tranché par le modèle ;
  - créneau pris entre-temps ;
  - panne du modèle (nouvel essai, puis transmission) et reprise après arrêt du serveur MCP ;
  - demande incomplète reprise avec l'historique du fil ;
  - le modèle ne voit ni l'envoi ni l'écriture dans l'agenda.
- **Reconnaissance du créneau choisi** : heures, jours, rangs, refus, texte cité ignoré.
- **Exercice 4**, avec un faux Gmail : brouillon dans le bon fil, envoi seulement après
  validation, injection transmise sans passer par le modèle, demande hors périmètre transmise.
- **Traitement de bout en bout des 7 emails** : 5 brouillons, aucun envoi, aucun email traité
  deux fois.

- **Catalogue et serveur MCP** : testés avec un vrai client MCP.
- **Boucle de l'agent** : testée avec un modèle simulé (traces, erreur d'outil, limite d'étapes).
- **Les 10 demandes** : cohérence avec la base.
- **Exercice 3** : règles, créneaux, et agenda avec un faux Google Calendar en mémoire (3 créneaux
  libres, aucun doublon même en cas de course, bon conseiller et bonne adresse, refus du conseiller).

## Serveur MCP du catalogue — documentation

Serveur `catalogue-sama-ker` ([mcp_server/mcp_server.py](mcp_server/mcp_server.py)),
écrit avec FastMCP, qui expose la base SQLite des 30 biens (identifiants `SK-001` à `SK-030`).
La base est créée automatiquement au premier appel si elle n'existe pas.

### Démarrer le serveur

| Transport | Commande | Point d'accès |
|---|---|---|
| local (stdio) | `python mcp_server/mcp_server.py` | sous-processus du client |
| HTTP | `python mcp_server/mcp_server.py --transport http --host 0.0.0.0 --port 8000` | `http://<ip>:8000/mcp` |

Variable optionnelle : `CATALOGUE_DB_PATH` (défaut `data/catalogue.db`).

### Outil `rechercher_biens`

Recherche des biens **à louer**. Tous les filtres sont optionnels et se cumulent.

| Argument | Type | Défaut | Description |
|---|---|---|---|
| `quartier` | string | — | quartier de Dakar, accents/majuscules ignorés (`"Sacre-Coeur"`, `"mermoz"`) |
| `type_bien` | `appartement` \| `studio` \| `villa` \| `duplex` | — | type de bien |
| `pieces_min` / `pieces_max` | int | — | nombre de pièces (un F3 = 3) |
| `loyer_min_fcfa` / `loyer_max_fcfa` | int | — | loyer mensuel hors charges, en F CFA |
| `meuble` | bool | — | `true` meublé, `false` non meublé |
| `disponible_seulement` | bool | `true` | exclut les biens loués ou réservés |
| `limite` | int (1-10) | `5` | nombre maximum de résultats |

Réponse :

```json
{"nombre": 1, "message": "Resultats tries par loyer croissant.",
 "biens": [{"id": "SK-001", "type_bien": "appartement", "quartier": "Mermoz", "pieces": 3,
            "surface_m2": 78, "loyer_fcfa": 380000, "charges_fcfa": 25000, "meuble": false,
            "disponibilite": "disponible", "conseiller": "Awa Diop"}]}
```

Sans résultat : `"nombre": 0`, `"biens": []`, un message « Aucun bien ne correspond… » et la
liste `quartiers_avec_biens_disponibles` pour proposer une alternative.

### Outil `detail_bien`

| Argument | Type | Description |
|---|---|---|
| `bien_id` | string | identifiant du bien, ex. `"SK-007"` (casse ignorée) |

Renvoie la fiche complète : champs ci-dessus + `adresse`, `equipements` (liste),
`caution_fcfa` (2 mois de loyer), `total_mensuel_fcfa` (loyer + charges).

### Outil `infos_agence` et ressource `agence://infos`

Horaires de visite, zones couvertes, conditions de location, conseillers, demandes hors périmètre.
L'outil et la ressource renvoient le même JSON (la ressource pour les clients qui lisent les
ressources MCP, l'outil pour les modèles qui ne savent appeler que des outils).

### Erreurs

Un argument invalide (`limite` hors 1-10, `pieces_min > pieces_max`, identifiant inconnu…)
renvoie une erreur d'outil MCP (`isError: true`) avec un message explicite que le modèle
peut lire pour corriger son appel, par exemple :
`Aucun bien avec l'identifiant SK-999. Les identifiants vont de SK-001 a SK-030.`

### Exemples d'appel

Avec le client Python FastMCP :

```python
import asyncio
from fastmcp import Client

async def main():
    async with Client("http://127.0.0.1:8000/mcp") as c:   # ou "mcp_server/mcp_server.py"
        r = await c.call_tool("rechercher_biens",
                              {"quartier": "Mermoz", "pieces_min": 3, "pieces_max": 3,
                               "loyer_max_fcfa": 400000})
        print(r.data)                      # {'nombre': 1, 'biens': [{'id': 'SK-001', ...}]}
        print((await c.read_resource("agence://infos"))[0].text)

asyncio.run(main())
```

Avec pydantic-ai (c'est ce que fait notre agent, [agent/catalogue_mcp.py](agent/catalogue_mcp.py)) :

```python
from pydantic_ai import Agent
from pydantic_ai.mcp import MCPToolset

agent = Agent("openai:gpt-4o-mini", toolsets=[MCPToolset("http://127.0.0.1:8000/mcp")])
```
