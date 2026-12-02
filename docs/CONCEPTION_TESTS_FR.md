# Version 1.0.5 — contrôles de qualité et limites connues

## Contrôles implémentés

- Analyse de flux RSS / Atom en français, arabe et anglais, publication datée, refus des URL hors liste.
- Filtrage des thèmes non souhaités (expositions, people, mode, cinéma, etc.).
- Déduplication d'article sur URL/identifiant et comparaison de titres, archive de sept jours.
- Extraction de paragraphes de pages publiquement accessibles, sans contourner les accès, dans la limite des robots.txt ; source non accessible = source ignorée.
- Rédaction originale Groq, avec Cloudflare Workers AI en secours ; JSON structuré avec identifiants des preuves, longueur adaptée aux faits, refus des répétitions de phrases, chiffres non étayés, passages copiés et références absentes.
- Relecture factuelle obligatoire de chaque nouvelle rédaction avec ses preuves sources, puis réapplication des contrôles avant publication.
- Source(s) cliquable(s) à la fin de chaque article ; photos limitées aux fichiers Commons sous licence compatible, sinon image neutre locale.
- Contrat JSON strict, manifeste SHA-256, stockage hors ligne, archives de sept jours, lecture plein écran, trois thèmes et police réglable.
- Secrets uniquement dans GitHub Actions ; pas de jeton dans l'APK, dans les éditions JSON ni dans les logs.
- APK release signé en permanence, aucun artifact debug destiné à l'installation finale.

## Longueur adaptée aux preuves

Le plan de rédaction s'appuie sur la matière distincte des sources : nombre de blocs utiles, quantité de faits et angles documentés comme le contexte, les causes, les conséquences ou les suites. Les copies normalisées d'un même bloc ne font pas augmenter cette richesse. Un seul article de presse substantiel peut justifier un développement ; multiplier les reprises d'une dépêche courte ne suffit pas.

Les formats **bref**, **synthèse** et **analyse** donnent une longueur indicative propre au sujet. Cette indication n'est jamais un minimum de validation. Une actualité utile peut rester à 80, 150 ou 270 mots si elle explique suffisamment les faits disponibles, tandis qu'une autre peut être plus développée. Aucune durée totale du journal n'est imposée.

- Nouvelles actualités : **80–700 mots**, avec preuves pour chaque paragraphe et contrôle des répétitions. Le contrat publié et le lecteur restent compatibles avec les anciennes éditions de 80–780 mots.
- Tour de l'actu en France : **140–400 mots**, **trois ou quatre sujets**, chacun dans son propre paragraphe ; la couverture de tous les sujets fournis est vérifiée.
- Au maximum deux tentatives éditoriales pour un article. Un texte recevable plus court que sa longueur indicative ne déclenche pas une reprise pour l'allonger.

| Réponse demandée | Budget de sortie Groq | Budget de sortie Cloudflare |
| --- | ---: | ---: |
| Bref | 1 800 tokens | 1 800 tokens |
| Synthèse | 2 800 tokens | 2 800 tokens |
| Analyse | 3 800 tokens | 3 300 tokens |
| Tour de France | 2 600 tokens | 2 600 tokens |
| Histoire | 450 tokens | 450 tokens |

Ces plafonds de réponse ne fixent pas une longueur de prose et ne représentent pas la consommation effective. Les garde-fous par exécution, les quotas du compte et les contrôles éditoriaux restent distincts. Une édition partielle peut résulter de preuves insuffisantes ou de refus de qualité sans erreur de quota.

## Relecture factuelle obligatoire

Après une première validation du brouillon, une seconde lecture par le fournisseur utilise **les mêmes preuves sources**. Le brouillon et les métadonnées restent des données à examiner : le titre antérieur ou la date de publication ne prouvent pas la date d'un événement. La relecture vérifie les entités et leurs fonctions, les auteurs des actes et des citations, les antécédents des pronoms, les quantités, les comparaisons, les conditions et les repères temporels. Elle doit notamment distinguer une société de son client, un bilan à une date précise d'un bilan courant, une déclaration préparée de propos prononcés, et une hypothèse d'une décision acquise.

La consigne conserve l'ordre, le nombre exact de paragraphes et les explications utiles. Elle corrige seulement ce que les preuves établissent, retire les affirmations non étayées et les généralités sans fait, sans imposer de minimum commun ni résumer systématiquement le texte. Chaque paragraphe revu doit rester relié aux preuves qui le justifient.

La réponse de revue repasse les filtres de structure, de références, de chiffres, de longueur, de répétitions, de langue et de doublons. Le nombre de paragraphes est contrôlé ; les règles propres aux sujets du tour de France restent applicables. Si la relecture est indisponible ou invalide, le nouveau brouillon ne peut pas être publié sans elle.

**Rédaction et revue utilisent les mêmes compteurs et plafonds** : 18 appels au maximum et un seuil local de 65 000 tokens consommés chez Groq par exécution. Les reprises éventuelles consomment ces plafonds ; aucun budget payant supplémentaire n'est créé. La relecture est un contrôle automatique imparfait, pas une certification humaine de l'exactitude.

## Rubriques datées et lecture hors ligne

La vue du jour suit le calendrier **Europe/London**, indépendamment de l'heure de publication du journal. La sélection d'une archive demande les rubriques de cette date précise. Les trois cartes restent présentes : contenu disponible, état de chargement ou état d'indisponibilité avec possibilité d'actualiser.

Les corpus de 30 hadiths et 24 portraits vérifiés sont copiés depuis `config/` dans les assets à la compilation. Ils sont validés avec les mêmes règles de texte, de références et de provenance que les publications reçues. La rotation locale correspond à celle de Python, y compris pour les dates antérieures au point de départ des portraits. Une note serveur validée pour la date demandée passe avant la sélection locale. La sélection embarquée fonctionne sans réseau ni cache préexistant et ne consomme aucun token.

La préparation historique utilise un fichier indépendant, `history-ready.json`, contenant une ou deux notes pour la date britannique de sa publication et/ou le lendemain. Le client vérifie son format, les sources, les dates et l'horodatage ; une publication datée de plus de cinq minutes dans le futur est refusée. La note du lendemain peut être enregistrée en avance, mais ne s'affiche pas avant son véritable jour. Le contrôle serveur des urgences peut promouvoir une préparation arrivée à échéance sans appel IA.

Si aucune histoire du jour n'est disponible, la vue du jour peut garder la dernière note des sept jours conservés, avec sa date réelle et un message d'attente. Une archive ne remplace jamais sa note manquante par celle d'un autre jour. Une erreur réseau ou un fichier invalide ne remplace pas un cache sain. Les téléchargements des différents compléments sont indépendants du journal et sont également effectués lors du rafraîchissement en arrière-plan.

La génération d'une histoire inconnue dispose d'une tentative par date et d'une seule reprise différée après une erreur temporaire reconnue. La préparation de demain ne réinitialise pas les tentatives d'aujourd'hui. Les notes déjà vérifiées ou en cache sont réutilisées.

La durée totale affichée compte les mots des articles et des trois rubriques actuellement sélectionnés, puis applique une seule estimation à 170 mots par minute, arrondie vers le haut. Elle inclut notamment le texte arabe, sa traduction et son explication. Les arrondis individuels des articles ne sont plus additionnés pour calculer ce total.

## Maintenance des publications existantes

La commande `python -m generator.app.revise --site site/v2 --recent 1` révise la dernière édition existante parmi les sept jours conservés ; `--recent 2` sélectionne les deux dernières. Le workflow propose cette seconde opération avec l'option manuelle `rewrite_recent`, désactivée par défaut. **Le cron quotidien ne lance pas cette maintenance.**

La révision récupère les véritables sources citées ; les anciennes synthèses générées ne servent jamais de preuves. Elle conserve les dates, le nombre d'articles, les images et l'identité des articles. Si une source est inaccessible, si une réponse est rejetée ou si un plafond fournisseur est atteint, l'article précédent reste présent. Une édition complète ne doit pas perdre ses rubriques requises. Chaque édition demandée utilise les limites existantes du fournisseur, sans créer de nouvelle édition du jour.

L'option `--review-existing`, combinable avec `--recent 1` ou `--recent 2`, fournit le texte existant comme **brouillon non fiable** à la relecture, pour éviter une régénération inutile. Seuls les extraits réellement récupérés servent de preuves. Les explications étayées et la structure sont conservées, puis les filtres complets sont réappliqués. Le tour de France est reconstruit à partir de ses sujets pour maintenir leur correspondance avec les preuves. Exemple : `python -m generator.app.revise --site site/v2 --recent 2 --review-existing`.

Les fichiers ne sont écrits qu'après validation du contrat. Les manifestes et les archives sont mis à jour sans faire reculer la dernière publication ; `revision-health-YYYY-MM-DD.json` décrit les articles révisés ou conservés. La commande locale modifie les fichiers de publication ; leur mise en ligne appartient au workflow.

Un article conservé après échec de maintenance n'est pas pour autant nouvellement vérifié. Lorsqu'une erreur précise a été signalée, contrôler que la correction attendue figure effectivement dans le texte et que le diagnostic ne signale pas seulement une version conservée.

## Scénarios de régression à vérifier

Les tests automatiques du dépôt couvrent les comportements suivants. Leur présence ne confirme pas une réussite de CI ; consulter les résultats d'exécution et compléter par un essai sur appareil.

| Situation | Résultat attendu |
| --- | --- |
| Sources de richesses différentes | Formats et longueurs indicatives adaptés ; aucune longueur commune imposée. |
| Une source riche ou des copies d'un extrait | La source riche peut recevoir une analyse ; les copies n'augmentent pas la matière distincte. |
| Article utile plus court que le plan | Acceptation entre 80 et 700 mots sans reprise de remplissage. |
| Trois ou quatre sujets français | Autant de paragraphes distincts, couverture complète et plafond de 400 mots. |
| Relecture factuelle d'un brouillon | Entités, attributions, conditions et dates contrôlées contre les preuves ; structure conservée et filtres réappliqués. |
| Échec ou absence de budget de revue | Aucun nouveau brouillon publié sans relecture validée ; appels de revue inclus dans les plafonds communs. |
| Minuit avec fichiers serveur de la veille | Hadith et portrait du nouveau jour disponibles localement ; histoire préparée affichée ou ancienne note clairement datée. |
| Passage à minuit en heure d'été | La date de Londres commande l'affichage, même si UTC indique encore la veille. |
| Premier lancement sans réseau ni cache | Hadith et portrait embarqués lisibles ; états explicites pour le journal et l'histoire manquants. |
| Publication future ou fichier mal formé | Refus du fichier concerné, conservation des contenus sains, aucune note future affichée. |
| Archive sélectionnée | Seulement la note de la date choisie ; absence expliquée si elle manque. |
| Durée totale de lecture | Calcul sur les articles et rubriques affichés, sans addition des arrondis par article. |
| Échec de révision d'une édition | Conservation des articles précédents, des dates et de la publication saine. |

## Contrôles à exécuter sur le vrai déploiement

- Compilation Android sur GitHub Actions, installation sur Galaxy A56.
- Test sur le réseau réel de chaque flux RSS : certains flux peuvent être bloqués ou ne plus exister. Le journal ne doit jamais prétendre avoir consulté une source indisponible.
- Test Groq/Cloudflare dans GitHub Actions avec les secrets du dépôt, nombre d'articles acceptés, nombre de mots réels, rejets et limites fournisseurs réellement rencontrées.
- Migration initiale vers `/v2/` sans modifier les octets des anciennes éditions ; refus de déploiement si le nouveau manifeste manque ou si les contrôles SHA-256 échouent.
- Rubriques datées indépendantes : histoire de deux ou trois phrases, hadith développé, portrait de cinq ou six phrases, cache sain conservé en cas d'erreur. Vérifier le téléchargement de la préparation historique puis le passage à minuit en mode hors ligne.
- Vérifier que l'APK 1.0.5, code 6, s'installe par-dessus la version précédente avec la même signature, conserve les préférences et contient les deux corpus vérifiés.
- Test photos Wikimedia Commons et illustration de secours en mode hors ligne.
- Test notification à l'heure britannique lors des changements d'heure d'été et d'hiver. WorkManager n'assure pas une minute précise.

## Limites importantes

Le système est **automatique** : une vérification humaine de tous les faits n'est pas disponible. Les validations automatiques ne garantissent pas l'absence d'hallucinations ou de traductions erronées. Les synthèses doivent être lues avec esprit critique, surtout dans les conflits. Aucune source n'est considérée comme infaillible.

Les médias peuvent révoquer un flux, modifier leurs conditions, interdire certains usages automatisés ou limiter leurs robots. La liste des sources n'est pas une garantie qu'elles fourniront chacune des articles tous les jours.

L'objectif reste six actualités, sept au maximum. Une édition complète exige suffisamment de faits vérifiables et les rubriques France et Royaume-Uni ; aucune durée ni longueur globale n'est imposée. Les contrôles de répétition sont lexicaux et ne détectent pas toute reformulation redondante. Les rotations religieuses utilisent des sélections finies, qui se répètent au terme de leur cycle et doivent être enrichies après vérification de nouvelles sources. Sans histoire préparée ou déjà enregistrée, l'application ne peut pas inventer une note hors ligne. La dernière édition correctement datée reste accessible si aucune édition nouvelle ne peut être publiée.

**Aucun besoin d'une clé supplémentaire ou d'une API payante n'est confirmé pour les défauts corrigés dans cette version.** Aucun abonnement n'est activé. Les diagnostics de quotas et de consommation doivent rester consultables avant toute décision de changement ; une seconde clé Groq dans la même organisation n'ajoute pas de quota.
