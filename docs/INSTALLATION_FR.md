# Installer L'actu du jour — guide simple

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

### Mettre à jour vers la version 1.0.4

Télécharge le nouvel APK signé et installe-le par-dessus **L'actu du jour** déjà installé. Ne désinstalle pas l'application : ses réglages de lecture et ses éditions locales restent ainsi conservés. La version 1.0.4 affiche les articles concis, le hadith expliqué plus longuement, l'histoire raccourcie et le portrait quotidien. Ouvre ensuite l'application et appuie sur l'icône d'actualisation. Les versions antérieures conservent leurs anciennes éditions ; les nouvelles publications utilisent le flux `/v2/`.

Le workflow **Vérifier les urgences graves** consulte les flux toutes les quinze minutes, sans clé IA. GitHub peut retarder les vérifications. L'application actualise les compléments lorsqu'elle est visible ; cette nouveauté n'ajoute pas de notification d'urgence lorsque l'application est fermée.

## 5. Publier ton premier vrai journal

Dans **Actions → Publier le journal quotidien → Run workflow**, sélectionne `main` et coche `force_refresh` pour recontrôler et compléter l'édition du jour si nécessaire. L'exécution doit générer de vrais articles à partir de sources récupérées et des fournisseurs configurés. Les données existantes sont restaurées avant toute génération.

Si une édition reste partielle, consulte `v2/health.json` et les logs : ils distinguent les sources manquantes, les rejets de qualité, les limites internes et les erreurs des fournisseurs. Un sujet court peut être publié s'il est étayé ; aucune rédaction n'est allongée pour atteindre 300 ou 450 mots. Un workflow vert ne garantit pas six articles : le statut de l'édition et son diagnostic font foi.

Une fois **Publish Daily** vert, ouvre l'application et appuie sur l'icône d'actualisation. Les articles seront téléchargés automatiquement et consultables sans connexion pendant sept jours.

## Signatures, notifications, budget

- Toutes les futures compilations doivent utiliser **exactement les mêmes quatre secrets `LADJ_*`**. Garde deux sauvegardes sécurisées du ZIP privé.
- Active les notifications lorsque Android le propose. Android et GitHub peuvent retarder la publication au-delà de 17 h ; la notification n'est envoyée que lorsque le journal daté du jour est téléchargé par la tâche de fond.
- Garder **Cloudflare Workers Free**, sans abonnement, et surveiller le quota commun à toutes les applications du compte (L'actu du jour + My Daily World).
- Les APK et les articles sont distribués gratuitement via GitHub, sous réserve du respect des quotas et conditions de leurs services.
