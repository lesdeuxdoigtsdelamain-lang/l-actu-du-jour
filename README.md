# L'actu du jour — journal personnel Android en français

**Version 1.0.5 — Samsung Galaxy A56, Android 9+.**

Une application de lecture volontairement sobre : cartes d'actualité illustrées, synthèses françaises dont la longueur dépend des faits disponibles, consultation des sources, mode lecture plein écran, polices ajustables, trois thèmes, marquage des articles lus, et archive hors ligne de sept jours. **Sans publicité, compte, quiz, suivi de lecture ni clé de fournisseur IA dans l'APK.**

## Architecture

- `android/` — application native Kotlin / Jetpack Compose ; lecture locale d'éditions statiques JSON validées par SHA-256.
- `generator/app/` — collecte RSS/Atom en français, arabe et anglais ; extraction du contenu public lorsque autorisée ; regroupement conservateur des informations et anti-doublons ; génération Groq (Cloudflare en secours) avec preuves, contrôles et comparaison des événements publiés sur les sept derniers jours.
- `config/sources.json` — registre éditable des flux. Les échecs d'accès et les flux non vérifiés ne sont jamais cachés ; voir `site/v2/health.json`.
- `site/` — données publiques sur GitHub Pages ; **aucune information privée**.
- `.github/workflows/` — publication automatisée du journal à 17:05 (Europe/London) avec seconde tentative à 18:20, compilation signée.
- `schema/edition.schema.json` — format public strict des éditions.
- `generator/app/extras.py` et `schema/extras.schema.json` — compléments facultatifs et indépendants des articles : alertes graves et rubrique historique courte, publiés dans `site/v2/extras.json`.
- `schema/history-ready.schema.json` — préparation de la note historique du lendemain dans `site/v2/history-ready.json`, téléchargée séparément et affichée seulement à sa véritable date.
- `generator/app/hadith.py`, `config/hadith-reviewed.json` et `schema/hadith.schema.json` — hadith quotidien issu d'une sélection vérifiée, publié séparément dans `site/v2/hadith.json`, sans appel IA.
- `generator/app/portraits.py`, `config/portraits-reviewed.json` et `schema/portraits.schema.json` — portraits de figures de l'histoire musulmane, vérifiés sur des sources savantes arabes et publiés dans `site/v2/portraits.json`, sans appel IA.
- Les deux corpus religieux vérifiés sont aussi copiés dans l'APK à la compilation pour permettre la sélection quotidienne sans réseau. `generator/app/depth.py` adapte le plan de rédaction aux preuves ; `generator/app/revise.py` permet une révision explicite d'éditions déjà publiées.

## Actualités et rubriques quotidiennes — version 1.0.5

- **Six actualités visées, sept au maximum**, avec une date du jour toujours visible selon le fuseau Europe/London. La matière de chaque sujet détermine son développement : faits, déroulement, contexte, conséquences et suites lorsqu'ils sont documentés. Le plan peut être bref, de synthèse ou d'analyse ; une seule source de presse riche peut justifier un texte développé. Les copies d'un même extrait n'augmentent pas cette richesse.
- Les longueurs proposées au rédacteur sont **indicatives**, propres à chaque sujet, sans minimum de remplissage ni durée totale à atteindre. Les contrôles autorisent 80–700 mots pour une nouvelle actualité, mais n'exigent jamais qu'elle atteigne sa longueur indicative. Les répétitions de phrases sont contrôlées avant publication.
- Chaque nouvelle rédaction passe ensuite par une **relecture factuelle obligatoire avec les mêmes preuves sources**. Elle vérifie les personnes et leurs fonctions, les auteurs des propos ou des actes, les conditions, les comparaisons et les dates. Elle conserve le développement utile et le nombre de paragraphes ; les contrôles de structure, de preuves, de chiffres, de répétitions et de doublons sont réappliqués à son résultat. Un nouveau brouillon sans relecture validée n'est pas publié. Cette vérification par modèle reste imparfaite et ne constitue pas une validation humaine.
- Les sujets issus de rédactions de presse passent avant les communiqués institutionnels. Les preuves, chiffres, dates et sources restent contrôlés ; les annonces d'organisations sont attribuées explicitement.
- **« Hadith du jour »** affiche le texte arabe, le rapporteur et la référence en arabe, le degré d'authenticité, une traduction du sens en français et une explication développée en deux paragraphes, avec un lien vers la source arabe et le nom du savant.
- La première sélection provient exclusivement des explications arabes d'**Ibn Bâz sur son site officiel**. Les références et les textes sont vérifiés lors de l'ajout au registre ; les traductions et les explications françaises sont des reformulations éditoriales, non des traductions officielles du site. Aucun modèle n'invente quotidiennement un hadith ni son degré d'authenticité.
- Une entrée différente est choisie chaque jour dans ce registre, selon la date britannique, avec un cycle de rotation complet avant répétition. La collection peut être enrichie après vérification de nouvelles sources. La rubrique n'est pas une recherche Web nouvelle à chaque ouverture et ne consomme **aucun token Groq ou Cloudflare**.
- Le hadith change indépendamment de l'édition d'actualité du soir. La sélection vérifiée de 30 hadiths est embarquée : même sans réseau ni précédent téléchargement, le lecteur peut choisir le hadith de la date britannique. Une note serveur validée pour cette même date reste prioritaire. Un fichier invalide ne remplace pas la copie saine et ne bloque pas le journal.
- **« Une figure de l'islam »**, immédiatement sous le hadith, présente une personnalité en cinq ou six phrases : identité, rôle, contribution et transmission. La première sélection comporte 24 portraits, en commençant par Al-Arqam le 29 novembre 2026 ; elle privilégie des compagnons, savants et transmettrices moins souvent évoqués. Les notices sont tirées du *Siyar Aʿlām al-Nubalāʾ* d'al-Dhahabî en arabe, avec des liens vers les passages précis. La rotation suit la date britannique et ne répète aucun portrait avant la fin de la sélection. Elle pourra être enrichie après vérification de nouvelles notices.
- Les 24 portraits vérifiés sont également embarqués et suivent la même rotation que le serveur. Dans la vue du jour, les trois rubriques suivent le calendrier britannique ; dans une archive sélectionnée, elles correspondent à la date de cette archive. Une rubrique absente affiche son état et permet de réessayer ; elle ne disparaît plus silencieusement.
- La **lecture estimée** additionne les mots des articles et des trois rubriques actuellement présentés, puis calcule une seule durée indicative. Elle n'additionne plus les arrondis de chaque article et ne sert pas d'objectif à remplir.
- Installer **1.0.5** apporte ces corrections de passage à minuit, de lecture hors ligne et de durée. L'application conserve `/v2/`, son identifiant Android et sa clé de signature. La mise à jour par-dessus la version installée conserve les réglages et archives locales. Le contenu racine destiné aux anciennes versions reste intact.

## Urgences et « Ce jour-là »

- Les **alertes graves récentes** apparaissent en rouge tout en haut du fil, y compris pendant la consultation d'une archive. La sélection est prudente : événement grave, sources concordantes, exclusion des anniversaires, procès, menaces et exercices. Elle repose sur les flux français configurés et peut manquer un événement ou se tromper ; elle ne garantit pas une couverture exhaustive.
- Une vérification des flux est programmée **toutes les quinze minutes**, sans appel Groq ni Cloudflare. L'application consulte le résultat à l'ouverture, à l'actualisation manuelle et toutes les soixante secondes lorsqu'elle est visible. Les alertes périmées disparaissent aussi hors ligne. Les tâches GitHub peuvent être retardées : ce dispositif n'est pas un service d'alerte instantanée.
- **« Ce jour-là »** est un encadré après les articles : même jour et même mois que la date affichée, année passée, deux ou trois courtes phrases, date historique et sources consultables. La longueur affichée dépend de l'écran et de la taille de police. Cet encadré, le hadith et le portrait s'ajoutent aux six ou sept actualités.
- L'historique est conservé sept jours. Le passage quotidien prépare aussi la note du lendemain dans un fichier séparé. L'application peut la télécharger en avance, y compris lors de son rafraîchissement en arrière-plan, mais attend minuit à Londres pour l'afficher. Le serveur peut ensuite la transférer dans les compléments du jour sans nouvel appel IA.
- Si la note du jour n'est pas disponible, la vue du jour conserve la dernière note vérifiée avec **sa vraie date** et une indication d'attente. Une archive ne reçoit jamais une note d'une autre date. Sans note utilisable, l'encadré reste visible avec son état et un bouton d'actualisation.
- Une note déjà produite ou revue est réutilisée. La génération historique dispose d'une tentative par date, avec une seule reprise différée en cas d'erreur temporaire reconnue. Le registre des tentatives reste distinct pour aujourd'hui et demain. Si les preuves ou le fournisseur manquent, aucune anecdote n'est inventée pour remplir l'encadré.
- Les anciennes notes historiques déjà mises en cache sont raccourcies à partir de leurs phrases vérifiées, sans réécriture IA. Les anciens fichiers locaux restent compatibles avec le lecteur.

## Comprendre les limites de génération

Les diagnostics publics dans `/v2/` distinguent les rejets éditoriaux, les plafonds locaux et les erreurs des fournisseurs. Les codes d'erreur structurés reconnus permettent notamment de distinguer un JSON de génération refusé d'une erreur de quota. Un échec JSON récupérable consomme une des tentatives déjà prévues sans désactiver le fournisseur pour tous les articles suivants ; le contrôle des faits reste obligatoire. `extras-health.json` suit les alertes et l'histoire ; `hadith-health.json` et `portraits-health.json` indiquent les sélections quotidiennes et leur consommation IA nulle. Aucun de ces fichiers ne contient de clé, de corps de requête ou d'extrait privé de source.

La version 1.0.5 donne davantage de place aux sujets documentés, avec les plafonds de sortie suivants. Ce sont des budgets de réponse du fournisseur, pas des nombres de mots à produire ni une consommation imposée.

| Format choisi selon les preuves | Groq | Cloudflare en secours |
| --- | ---: | ---: |
| Bref | 1 800 tokens | 1 800 tokens |
| Synthèse | 2 800 tokens | 2 800 tokens |
| Analyse | 3 800 tokens | 3 300 tokens |
| Tour de l'actu en France | 2 600 tokens | 2 600 tokens |
| Note historique | 450 tokens | 450 tokens |

Les textes utiles plus courts ne sont pas régénérés pour atteindre une longueur indicative. Les limites et les reprises restent bornées ; les hadiths et portraits ne consomment aucun token.

La rédaction utilise `openai/gpt-oss-120b` chez Groq. **Rédaction et relecture partagent le plafond de 18 appels et le seuil local Groq de 65 000 tokens consommés par exécution** : la revue n'ouvre aucun second budget. Le contrôle s'effectue entre les appels ; une réponse peut dépasser légèrement le seuil avant l'arrêt suivant. Ces protections logicielles sont distinctes des quotas du compte et n'activent aucun paiement. Un grand nombre de textes refusés peut donc produire une édition partielle sans aucune erreur de quota de Groq.

Groq applique ses limites à l'organisation : **une deuxième clé de la même organisation n'ajoute pas de quota**. Les limites exactes sont à consulter dans le compte ; la documentation publique indique actuellement 30 requêtes/minute, 1 000/jour, 8 000 tokens/minute et 200 000/jour pour le modèle utilisé. Voir [la documentation officielle Groq](https://console.groq.com/docs/rate-limits). Un HTTP 429 est enregistré comme une limite fournisseur, même si la courte reprise a réussi. Aucun passage automatique à une offre payante n'est prévu.

**À ce stade, aucun besoin de clé supplémentaire ni d'API payante n'est confirmé.** La disparition des rubriques à minuit provenait de la sélection des dates dans le lecteur ; les textes trop uniformes nécessitaient un changement éditorial. Les diagnostics distinguent ces défauts des limites d'API. L'application n'active aucun abonnement ni paiement.

## Déploiement

Lire **[docs/INSTALLATION_FR.md](docs/INSTALLATION_FR.md)** avant d'activer les automatisations.

### Secrets GitHub

- `GROQ_API_KEY` : clé du fournisseur de rédaction principal, stockée uniquement dans les secrets GitHub Actions.
- `CLOUDFLARE_ACCOUNT_ID` et `CLOUDFLARE_API_TOKEN` : à recopier dans le **nouveau dépôt** depuis vos propres valeurs Cloudflare.
- `LADJ_KEYSTORE_BASE64`, `LADJ_STORE_PASSWORD`, `LADJ_KEY_ALIAS`, `LADJ_KEY_PASSWORD` : fournis séparément dans le ZIP privé. **Ne jamais commiter ou transmettre ces secrets**.

Le dépôt doit s'appeler exactement **`l-actu-du-jour`** sous le propriétaire `lesdeuxdoigtsdelamain-lang` pour que l'URL de GitHub Pages préconfigurée soit correcte. Si le nom ou le propriétaire change, mettre à jour `BuildConfig.PAGES_URL` dans `android/app/build.gradle.kts` avant de compiler.

## Journalisme : règles et limites

- Objectif **six articles par jour, sept au maximum**. La longueur varie selon les faits à expliquer : une information ponctuelle peut être courte, un dossier documenté plus développé. L'acceptation technique couvre **80–700 mots**, sans minimum adaptatif imposé. Le contrat de lecture reste compatible avec les anciennes archives de 80–780 mots. Les compléments ne sont pas comptés comme actualités.
- Chaque édition complète comprend **un article consacré au Royaume-Uni** et **un unique Tour de l’actu en France**, de **140–400 mots**, regroupant **trois ou quatre sujets français du jour, chacun dans son propre paragraphe**.
- **Au maximum un sujet principalement consacré au Maroc**, quelle que soit sa rubrique. Aucun sujet Maroc obligatoire : les autres actualités peuvent prendre sa place.
- Contrôle des doublons par URL et par rapprochement des titres et textes français, pendant la sélection et après rédaction, dans la même édition et sur les sept jours précédents. Les sujets du tour de France sont mémorisés individuellement. Ce rapprochement automatique reste imparfait. Aucun remplissage artificiel.
- Des articles peuvent manquer si les sources ou le quota gratuit ne permettent pas une édition complète. **Jamais de faux contenu pour compléter une édition** : toute édition ne satisfaisant pas le nombre et les rubriques requises est marquée *partielle*. Une relance complète ou corrige les articles existants sans cumuler plusieurs versions du même événement. Une réécriture demandée avec `--rewrite-today` conserve l'édition saine précédente si la nouvelle tentative échoue, propose moins d'articles ou dégrade une édition complète.
- Depuis la version Android **1.0.1**, le manifeste séparé `archive.json` permet de récupérer les corrections des sept jours conservés, même lorsque la dernière édition n’a pas changé. Les vérifications de date, de format et SHA-256 restent obligatoires ; un échec conserve la copie locale saine.
- Pour les médias, des synthèses **originales** sont produites à partir de faits accessibles publiquement ; l'application ne reproduit pas le texte intégral ou les photos des médias protégés. Les articles et liens originaux restent cités.
- Les articles publiés restent du contenu produit automatiquement : les filtres vérifient preuves citées, longueur, chiffres et provenance, **mais n'assurent pas une vérification humaine ou une exactitude parfaite**. La traduction depuis l'arabe peut contenir des erreurs ; le lecteur peut consulter les sources à la fin.
- Il n'est pas garanti que chaque source réponde chaque jour. Les URL de flux changent, peuvent être bloquées, ou faire l'objet de restrictions contractuelles : **respecter les conditions et robots.txt des éditeurs** ; ne pas contourner un accès payant.
- Photographies uniquement avec attribution vérifiée sur Wikimedia Commons ; quand aucune photo réutilisable n'est disponible, la carte affiche automatiquement une **illustration de rubrique incluse dans l'APK**. Aucune photo de presse copiée.
- Coût récurrent cible : **0 £** tant que GitHub Actions / Pages et Workers AI restent disponibles dans leurs quotas gratuits. Aucun appel automatique payant ; quota modèle plafonné, échec sûr si les limites sont atteintes. Pour éviter toute facturation, rester sur Cloudflare Workers Free et désactiver les offres payantes.
- Publication visée à 17 h au Royaume-Uni, avec notification quand une véritable édition du jour est téléchargée. Les exécutions GitHub et les tâches Android peuvent être retardées ; **aucune garantie à la minute**.

## Réviser une ou deux éditions récentes

La maintenance peut relire les véritables sources des éditions déjà présentes, sans utiliser leurs anciennes synthèses comme preuves :

```bash
python -m generator.app.revise --site site/v2 --recent 1
# Pour les deux dernières éditions existantes parmi les sept jours conservés :
python -m generator.app.revise --site site/v2 --recent 2
```

Pour relire directement les textes existants sans les régénérer inutilement, ajouter `--review-existing` :

```bash
python -m generator.app.revise --site site/v2 --recent 1 --review-existing
python -m generator.app.revise --site site/v2 --recent 2 --review-existing
```

Dans ce mode, le texte existant sert uniquement de **brouillon à vérifier**, jamais de preuve. Les sources réelles sont récupérées à nouveau ; la relecture garde les explications étayées et corrige les affirmations que ces sources permettent de corriger. Le tour de France reste reconstruit par sujet afin de conserver les liens entre paragraphes et preuves. Les filtres de publication et les plafonds communs s'appliquent également à ce mode.

Cette commande conserve la date et le nombre d'articles de chaque édition. Un article dont les sources sont indisponibles, dont la réécriture échoue ou dont le fournisseur atteint une limite garde sa version précédente. Les corrections mettent à jour les manifestes et les archives sans faire reculer la dernière édition. Les résultats sont décrits dans `revision-health-YYYY-MM-DD.json`.

**Cette maintenance est distincte du cron quotidien.** Elle consomme les appels nécessaires avec les limites existantes, séparément pour chaque édition demandée. Dans le workflow de publication, l'option manuelle `rewrite_recent` révise les deux dernières éditions ; elle est désactivée par défaut. La commande locale prépare les fichiers ; le workflow assure ensuite leur validation et leur déploiement.

## Tests reproductibles

```bash
python -m pip install -r generator/requirements.lock
python -m pytest -q generator/tests
python -m generator.app.verify_site site
# Nécessite GROQ_API_KEY (ou les secrets Cloudflare) pour un vrai journal :
python -m generator.app.main --dry-run
```

Compilation via GitHub Actions : **Compiler l'APK signé**. Les tests Android couvrent notamment minuit, les changements d'heure, les archives et les corpus hors ligne. Leur présence dans le dépôt ne vaut pas réussite de compilation : vérifier le résultat de la CI, puis l'installation de l'APK signé et la publication réelle. Aucune édition fictive n'est prépubliée.
