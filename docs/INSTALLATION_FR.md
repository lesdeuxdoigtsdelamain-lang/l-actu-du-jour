# Installer L'actu du jour — version 1.0.5

Si l'application est déjà installée et que le dépôt fonctionne, passe directement à la rubrique **« Mettre à jour vers la version 1.0.5 »** ci-dessous. Il n'est pas nécessaire de recréer le dépôt, de remplacer les clés ou de souscrire une offre payante pour cette mise à jour.

## 1. Créer le nouveau dépôt GitHub

Créer un **nouveau dépôt public distinct de My Daily World** sur https://github.com/new, avec :

- Propriétaire : `lesdeuxdoigtsdelamain-lang`
- Nom exact : **`l-actu-du-jour`**
- Visibilité : **Public**
- Ne pas mettre la clé privée dans ce dépôt.

Les fichiers du ZIP source doivent apparaître **décompressés** à la racine du dépôt : `android/`, `generator/`, `config/`, `.github/` etc. **Ne pas déposer le ZIP comme un fichier unique**. Un client Git (GitHub Desktop) peut publier le dossier extrait. L'assistant ChatGPT peut également déposer les fichiers par GitHub après que son accès au nouveau dépôt a été autorisé.

## 2. Activer Pages

Dans le nouveau dépôt : **Settings → Pages → Build and deployment → Source : GitHub Actions**.

L'URL configurée dans l'APK est :
`https://lesdeuxdoigtsdelamain-lang.github.io/l-actu-du-jour/v2/` depuis la version 1.0.4.

## 3. Ajouter les secrets — à faire une seule fois

Dans le nouveau dépôt : **Settings → Secrets and variables → Actions → New repository secret**.

Ajoute les **sept** secrets suivants :

1. `CLOUDFLARE_ACCOUNT_ID` : même valeur que pour My Daily World.
2. `CLOUDFLARE_API_TOKEN` : même valeur existante pour Workers AI.
3. `LADJ_KEYSTORE_BASE64` : contenu du fichier ZIP privé `L-Actu-du-jour-CLE-PRIVEE.zip`.
4. `LADJ_STORE_PASSWORD` : même fichier privé.
5. `LADJ_KEY_ALIAS` : même fichier privé.
6. `LADJ_KEY_PASSWORD` : même fichier privé.
7. `GROQ_API_KEY` : clé Groq de rédaction principale. La clé reste uniquement dans les secrets GitHub Actions.

Ne mets jamais ces valeurs dans un message, une capture d'écran ou un dépôt public. Le ZIP privé doit rester en lieu sûr, hors GitHub. Il est **distinct de la clé de My Daily World**.

## 4. Compiler et installer sur ton Samsung Galaxy A56

Dans le nouveau dépôt : **Actions → Compiler l'APK signé → Run workflow → main**. Quand l'exécution devient verte, ouvre-la, descends jusqu'à **Artifacts**, télécharge **`L-actu-du-jour-SIGNED`** et extrais `L-actu-du-jour.apk`.

Envoie uniquement l'APK via WeTransfer/USB, puis installe-le sur le Galaxy A56. Il s'agit d'une nouvelle application avec son propre identifiant Android ; **ne désinstalle pas My Daily World**.

Ne télécharge **pas** `app-debug.apk` pour usage quotidien ; les debug sont signés temporairement. Les versions futures seront compilées avec la même clé privée et un `versionCode` plus élevé.

### Mettre à jour vers la version 1.0.5

Après réussite de la compilation signée, télécharge le nouvel APK et installe-le par-dessus **L'actu du jour** déjà installé. Ne désinstalle pas l'application : ses réglages de lecture et ses éditions locales restent ainsi conservés. La version 1.0.5 utilise le code Android 6, le même identifiant, la même clé de signature et le même flux `/v2/`. Ce guide ne confirme pas à lui seul qu'un APK a déjà été compilé ou publié : vérifie le résultat du workflow avant le téléchargement.

Ouvre ensuite l'application et appuie sur l'icône d'actualisation. Les changements sont les suivants :

- La longueur de chaque actualité dépend de ce qu'il faut expliquer et des faits disponibles. Une brève utile reste courte ; un sujet plus documenté peut être développé. Aucun texte ne doit remplir un quota de 150, 300 ou 450 mots.
- Les trois rubriques **« Ce jour-là »**, **« Hadith du jour »** et **« Une figure de l'islam »** restent présentes dans le fil. Si une rubrique manque, elle affiche son état et propose de réessayer.
- Les hadiths et portraits vérifiés sont inclus dans l'application. Ils peuvent donc changer à la date du jour, même sans connexion et sans premier téléchargement. Une publication serveur validée pour cette date passe en priorité lorsqu'elle existe.
- La note historique du lendemain peut être téléchargée la veille. Elle devient lisible à minuit à Londres, y compris hors ligne si elle a été enregistrée. Si elle manque encore, la dernière note disponible conserve sa vraie date, accompagnée d'une indication d'attente ; sans cache utilisable, un état d'indisponibilité apparaît.
- La durée **« lecture estimée »** comprend les articles et les rubriques affichés. Elle reste une indication ; l'application ne cherche pas à atteindre artificiellement vingt minutes.

Dans la vue **Aujourd'hui**, la date britannique commande les rubriques, même si le journal du soir n'est pas encore publié. Si tu sélectionnes une archive, les rubriques correspondent à cette date précise. Une note future ou ancienne n'est jamais présentée comme une note du jour.

Le workflow **Vérifier les urgences graves** consulte les flux toutes les quinze minutes, sans clé IA. GitHub peut retarder les vérifications. L'application actualise les compléments lorsqu'elle est visible ; cette nouveauté n'ajoute pas de notification d'urgence lorsque l'application est fermée.

## 5. Publier ton premier vrai journal

Dans **Actions → Publier le journal quotidien → Run workflow**, sélectionne `main` et coche `force_refresh` pour recontrôler et compléter l'édition du jour si nécessaire. L'exécution doit générer de vrais articles à partir de sources récupérées et des fournisseurs configurés. Les données existantes sont restaurées avant toute génération.

Si une édition reste partielle, consulte `v2/health.json` et les logs : ils distinguent les sources manquantes, les rejets de qualité, les limites internes et les erreurs des fournisseurs. L'objectif est six actualités, sept au maximum. Le contrôle technique accepte 80–700 mots par actualité ; il n'impose pas de minimum supplémentaire selon la richesse du sujet. Le tour de France regroupe trois ou quatre sujets dans autant de paragraphes, sur 140–400 mots au total. Un workflow vert ne garantit pas six articles : le statut de l'édition et son diagnostic font foi.

Après rédaction, une relecture factuelle obligatoire compare le brouillon aux mêmes preuves sources : qui parle ou agit, quelle fonction exerce chaque personne, quelles conditions et quelles dates s'appliquent. Elle conserve les explications utiles et le nombre de paragraphes, sans ramener tous les articles à une longueur commune. Le résultat repasse les contrôles de structure, de chiffres, de preuves et de répétitions avant publication. Si cette revue ne peut pas être validée, le nouveau brouillon n'est pas publié. Il s'agit d'un contrôle automatique supplémentaire, pas d'une garantie de vérification humaine.

Une fois **Publier le journal quotidien** réussi et les données du jour présentes, ouvre l'application et appuie sur l'icône d'actualisation. Les articles seront téléchargés et consultables sans connexion pendant sept jours. Le passage quotidien prépare également l'histoire du lendemain ; les contrôles d'urgences réutilisent ensuite cette préparation sans appel IA.

## 6. Revoir des éditions déjà publiées

Pour reprendre les deux dernières éditions depuis leurs sources réelles, ouvre **Actions → Publier le journal quotidien → Run workflow**, puis coche **`rewrite_recent`**. C'est une opération de maintenance explicite : elle est désactivée par défaut et n'est pas relancée par les horaires quotidiens. Elle conserve les articles précédents si les sources ne sont plus accessibles ou si une réécriture n'est pas validée.

Pour une intervention locale dans les fichiers de publication restaurés, les commandes équivalentes sont :

```bash
# Dernière édition existante parmi les sept jours conservés :
python -m generator.app.revise --site site/v2 --recent 1
# Deux dernières éditions existantes :
python -m generator.app.revise --site site/v2 --recent 2
```

Pour relire les textes déjà écrits sans les régénérer inutilement, ajoute **`--review-existing`** à l'une de ces commandes :

```bash
python -m generator.app.revise --site site/v2 --recent 1 --review-existing
python -m generator.app.revise --site site/v2 --recent 2 --review-existing
```

Le texte existant est alors un brouillon à contrôler ; il ne sert jamais de source. La relecture s'appuie sur les articles originaux récupérés à nouveau et conserve leur développement utile. Le tour de France est reconstruit pour garder un sujet et ses preuves par paragraphe.

La révision ne crée pas de nouvelle édition datée d'aujourd'hui. Elle garde les dates et le nombre d'articles, actualise les manifestes et produit un diagnostic `revision-health-YYYY-MM-DD.json` par date. Le workflow valide puis déploie les fichiers ; une commande locale seule ne les met pas en ligne. Les appels nécessaires utilisent les fournisseurs déjà configurés et leurs limites existantes.

## Signatures, notifications, budget

- Toutes les futures compilations doivent utiliser **exactement les mêmes quatre secrets `LADJ_*`**. Garde deux sauvegardes sécurisées du ZIP privé.
- Active les notifications lorsque Android le propose. Android et GitHub peuvent retarder la publication au-delà de 17 h ; la notification n'est envoyée que lorsque le journal daté du jour est téléchargé par la tâche de fond.
- Garder **Cloudflare Workers Free**, sans abonnement, et surveiller le quota commun à toutes les applications du compte (L'actu du jour + My Daily World).
- **Aucun besoin de clé supplémentaire ni d'API payante n'est confirmé pour ces corrections.** La disparition des rubriques à minuit était un problème d'affichage et de date. Une deuxième clé Groq de la même organisation n'augmente pas ses quotas ; les diagnostics doivent établir une limite réelle avant de modifier la configuration. Aucun paiement n'est activé par l'application.
- Le budget maximal de réponse s'adapte au sujet : 1 800 tokens pour une brève, 2 800 pour une synthèse, 3 800 pour une analyse, 2 600 pour le tour de France et 450 pour l'histoire. Cloudflare plafonne ses réponses à 3 300 tokens. Ces budgets ne sont ni des factures ni des nombres de mots à remplir ; hadiths et portraits n'utilisent pas d'IA au quotidien.
- Les appels de **rédaction et de relecture partagent les mêmes plafonds** : 18 appels au maximum et un seuil local de 65 000 tokens consommés chez Groq par exécution. La revue n'ajoute pas de budget séparé et n'active aucun paiement ; en maintenance, ces limites s'appliquent à chaque édition demandée.
- Les APK et les articles sont distribués gratuitement via GitHub, sous réserve du respect des quotas et conditions de leurs services.
