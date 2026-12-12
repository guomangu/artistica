# Revue statique du runtime et de l’opérateur

## Portée

Revue de code des frontières d’import, de l’activation plugin, des entrées et
sorties de fichiers, des messages CLI, des approbations, des ressources et des
limitations de confinement. Elle couvre `owow.adapters`, `owow.runtime` et
`owow.operator`. Elle ne remplace pas la revue du stockage SQLite et des
schémas.

Aucune commande du projet, installation, build, import, transformateur ou test
n’a été exécuté. Les contrôles comportementaux restent `DEFERRED_USER`.

## Packaging

`pyproject.toml` déclare le paquet `owow-content-framework` version `0.1.0`,
Python `>=3.10`, le module source sous `src/`, la commande console `owow` et
`python -m owow`. La syntaxe d’union `A | B` et les dataclasses à `slots=True`
justifient le plancher Python 3.10. Le paquet n’a aucune dépendance runtime ni
extra multimédia, IA ou GPU. Le backend de build setuptools est épinglé à
`75.8.0`; l’isolation PEP 517 peut nécessiter ce paquet au moment d’une
installation future. Ni build ni installation n’ont été lancés.

Depuis un checkout, `src` doit être présent dans `PYTHONPATH`; les guides
montrent la commande d’environnement nécessaire. Les composants emballés
incluent uniquement `owow*`, sans les inspirations locales. Les schémas JSON
canoniques sont sous `src/owow/schemas/` et déclarés comme package-data afin
qu’ils soient disponibles dans une distribution installée; aucune copie
parallèle à la racine n’est prévue. Le runtime ne les lit pas actuellement,
mais ils restent consultables comme ressources installées.

## Frontières d’import et de plugins

- Les modules opérateur et runtime importent les modules internes et la
  bibliothèque standard. La lecture d’un manifeste et la découverte
  enregistrent des contrats sans appeler leur entrypoint.
- Le fingerprint inspecte les fichiers source locaux et les versions de
  dépendances déclarées sans les installer. L’import de l’entrypoint n’est
  accessible qu’après vérification du digest de consentement; le registre
  revérifie le fingerprint avant le binding puis avant l’exécution.
- Chaque invocation CLI est un processus séparé. L’activation n’est pas
  persistée entre commandes; `run` et `resume` exigent les manifestes et
  digests explicitement associés.
- Une activation Python reste du code tiers dans le processus OWOW. Les
  fingerprints ne préviennent pas les effets d’un code malveillant et ne
  confinent ni accès fichiers, ni réseau, ni dépendances natives ou système.

## Chemins, fichiers et contenus

- Les fichiers JSON de plan sont lus avec une limite de 8 Mio et les manifestes
  d’adaptateur avec une limite de 1 Mio. Les deux lecteurs vérifient par
  `lstat` que le chemin désigne un fichier régulier et comparent son device/inode
  à celui du descripteur réellement ouvert; ils demandent aussi `O_NOFOLLOW`
  quand le système le fournit. Cette comparaison couvre le système sans ce
  drapeau et réduit la course entre la vérification du chemin et son ouverture.
- L’écriture des plans et l’export utilisent une création exclusive
  `O_EXCL`, le mode `0600` et `O_NOFOLLOW` quand disponible. Les exports
  relisent l’artefact par blocs de 64 Kio, recalculent son hash et sa taille,
  et retirent une sortie partielle en cas d’erreur.
- Le dernier composant du chemin de destination ne peut pas être remplacé.
  L’opérateur fournit le chemin et reste responsable du choix d’un répertoire
  de confiance; les parents du chemin ne constituent pas une sandbox.
- Le générateur de squelette refuse d’écraser un dossier plugin existant et
  n’importe pas son code. Une interruption pendant l’écriture peut toutefois
  laisser un squelette incomplet à nettoyer manuellement.
- Les handlers reçoivent des lecteurs et paramètres, des plafonds d’entrée et
  un `ExecutionContext`. Les sorties sont bornées en taille, chunks et
  cardinalité, puis publiées comme nouveaux artefacts. Les valeurs de contenu
  ne sont pas incluses dans les événements de démarrage d’étape.

## Messages, secrets et approbations

- Le CLI sérialise un sous-ensemble de champs structuré; les chemins locaux,
  URIs, paramètres, contenu brut et messages libres ne font pas partie de la
  projection publique. Les erreurs sont remplacées par des messages fixes.
- L’API ne transmet pas de credentials au plugin. Les utilisateurs ne doivent
  pas placer de secrets dans les paramètres, manifestes ou journaux; un plugin
  activé pourrait toutefois accéder à son environnement de processus.
- Les gates d’approbation sont liés au digest du plan et au contrat/à l’étape.
  Les décisions ne sont acceptées que pour l’unique demande correspondante sur
  un run `planned`; le stockage revalide l’état au moment de l’écriture.
  L’approbation métier et le consentement au code du plugin sont deux
  décisions indépendantes.

## Ressources, coûts et effets de bord

- Le runtime applique ses limites déclarées de bytes, chunks, cardinalités,
  budget de coût externe, réseau et GPU avant l’étape ou lors de la lecture des
  sorties. Une opération avec effets de bord doit déclarer et utiliser la clé
  d’idempotence stable transmise dans `ExecutionContext`.
- Les besoins mémoire/CPU et les timeouts déclarés restent des estimations ou
  des garanties absentes dans le runtime in-process. Un plugin Python peut
  consommer davantage de RAM/CPU ou ignorer la politique réseau/GPU après son
  activation; une exécution isolée est nécessaire pour une borne dure.
- Les budgets externes et la demande d’approbation décrivent le contrat. Ils
  ne prouvent pas le coût réel d’un service externe ni que celui-ci honore une
  clé d’idempotence.

## Limites de validation

Cette revue est statique. Elle ne prouve ni la conformité du package à un
installateur, ni les permissions effectives sur chaque système, ni le
comportement sous panne/concurrence, ni l’isolation d’un plugin. Les tests,
builds, imports, commandes CLI, handlers, plugins, BrowserOS, médias et
validations E2E restent `DEFERRED_USER`. Aucun modèle, VastAI ou téléchargement
n’a été utilisé.

Pour les transactions, la provenance, SQLite et les chemins/cache d’artefacts,
voir `docs/architecture/storage_security_audit.md` après intégration du volet
stockage.
