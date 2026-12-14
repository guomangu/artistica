# J147 — rattacher les candidats de scène aux PTS source exacts

## Grille d’acceptation statique

| Critère | État statique | Preuve à inspecter après intégration |
| --- | --- | --- |
| Le format `owow-mp4-scene-cuts-report-v1` reste rétrocompatible : les rapports historiques `schema_version: "1.0.0"` et leurs candidats sans `pts` restent acceptés par le schéma; le producteur émet `schema_version: "1.1.0"`, où chaque candidat doit avoir `timestamp_seconds`, `score_milli` et `pts`. Le schéma reste fermé. | Revue statique requise | Schéma plugin-owned Draft 2020-12 : condition versionnée v1.0/v1.1, clés/types/ranges et `additionalProperties: false` aux objets concernés. Handler J147 émet seulement la forme v1.1. |
| `pts` est un entier signé dans la plage int64 et, avec le `time_base` source vérifié, constitue le repère exact. Les PTS négatifs sont permis lorsqu’ils sont fournis par la source et préservés; `NOPTS`, une valeur non entière, hors int64, absente, répétée ou non strictement ordonnée échoue fermé. `timestamp_seconds` reste la représentation décimale d’affichage de scdet; elle peut être signée avec les horodatages source préservés et ne remplace pas le PTS exact. | Revue statique requise | Parsing entier sans flottant, bornes int64, validation d’ordre/unicité et construction du rapport; `-copyts` avant `-i`, sans `-start_at_zero`; schéma v1.1 signé et v1.0 inchangé. |
| La chaîne FFmpeg applique `scdet` avec `sc_pass=1` puis `showinfo=checksum=0`; elle transmet uniquement les frames candidates et expose leur PTS entier et le time_base du pad. Les journaux sont capturés de façon bornée et seuls les événements scdet, la configuration pertinente showinfo et ses lignes de frames sont analysés. | Revue statique requise | Arguments FFmpeg et whitelist `file`/`pipe`; parseurs stricts séparés pour événement, `config in` et frame showinfo; aucun thumbnail ou média dérivé. |
| Le handler exige exactement une configuration `showinfo config in time_base`, syntaxiquement valide, et vérifie l’égalité rationnelle avec le `time_base` ffprobe du flux global choisi. La valeur de chaîne `timestamp_seconds` n’est pas déclarée équivalente à un tick; le PTS en unités du time_base égal est l’autorité exacte. Une configuration absente, répétée, invalide ou différente échoue sans rapport. | Revue statique requise | Champs ffprobe du flux sélectionné; parseur de `config in`; normalisation/comparaison rationnelle; chemins d’échec avant exposition du résultat. |
| Les événements scdet et les lignes frame showinfo sont appariés par cardinalité et ordre; chaque candidat conserve son score scdet et le PTS de la frame correspondante. Une cardinalité divergente, une ligne absente/extra/répétée/ambiguë/malformée/tronquée, un PTS invalide ou désordonné, un score inférieur au seuil ou un dépassement de candidat échoue fermé. Aucune association approximative ou réordonnancement n’est fait. | Revue statique requise | Collecteurs bornés, compteurs, association séquentielle, contrôles du seuil, PTS et ordre avant sérialisation JSON. |
| Les caps permettent jusqu’à 4096 événements sans échec provoqué uniquement par la capture. Chaque ligne reconnue scdet/showinfo est limitée à 256 octets : 4096 paires tiennent dans 2 Mio; les autres diagnostics, y compris la configuration, sont limités à 1 Mio; la capture totale ne dépasse pas 3 Mio. Le rapport reste sous 512 Kio : le pire cas statique annoncé pour 4096 candidats est 430353 octets, y compris son enveloppe. | Revue statique requise | Limites par ligne et cumulées dans le handler/manifeste; calcul de pire cas lié aux longueurs de champs et int64; aucune troncature silencieuse. |
| Les caps J146 sont conservés : source MP4 ≤128 Mio, durée strictement positive ≤300 s, jusqu’à 8 flux, ffprobe JSON ≤1 Mio, 4096 candidats, un thread, délai global ≤600 s, staging temporaire ≤128 Mio et protocoles `file`/`pipe`. Le SHA-256 couvre les octets source exacts; la source reste intacte; aucune sortie partielle ou média n’est publiée. | Revue statique requise | Hash calculé au staging, manifeste/handler alignés, deadline, plafonds, staging temporaire et retour d’un rapport unique uniquement après validation complète. |
| L’utilisateur peut exploiter le couple `pts` + `time_base` pour repérer exactement la frame source, puis choisir/corriger ses marqueurs. `timestamp_seconds` reste utile à l’affichage; l’opération J16 continue à demander explicitement `window_start_ms`, sans conversion automatique ou promesse d’alignement à une milliseconde. | Revue documentaire requise | Guide audiovisuel, extraction vidéo et adaptateurs; exemple/versionnement, limites de conversion et contrôle humain. |
| Les documents signalent que `scdet`/`showinfo`, les codecs et la licence dépendent du build/configuration FFmpeg local. OWOW ne fournit, n’installe ni ne télécharge ces outils; aucun code ni dépendance n’est repris des références. | Revue documentaire requise | README, BENCHMARKS et guides; sources officielles consultées par l’orchestrateur, formulation prudente sur la licence du build. |

## Scénarios comportementaux réservés

| Cas à valider ultérieurement | Résultat attendu | État |
| --- | --- | --- |
| Rapport v1.0 historique avec candidats sans `pts`; rapport producteur v1.1 avec PTS positifs ou négatifs valides et time_base source correspondant | v1.0 reste lisible sans réinterprétation; v1.1 exige un PTS signé int64 par candidat et préserve exactement le PTS source sous `-copyts`. | `DEFERRED_USER` |
| Input présentant un PTS source négatif valide; `timestamp_seconds` d’affichage négatif | Le PTS signé est conservé sans rebasage; le schéma v1.1 accepte l’affichage signé. Aucun zéro artificiel n’est ajouté. | `DEFERRED_USER` |
| Filtre showinfo rapporte un time_base absent, multiple, invalide ou différent du time_base ffprobe sélectionné | Échec fermé, sans rapport. | `DEFERRED_USER` |
| Événements scdet et frames showinfo absents, supplémentaires, ambigus, tronqués ou de compte/ordre différent | Échec fermé; aucune association partielle ni PTS estimé. | `DEFERRED_USER` |
| PTS NOPTS, absent, malformé, hors int64, répété ou non strictement croissant | Échec fermé sans rapport; les PTS négatifs valides ne sont pas rejetés pour leur signe seul. | `DEFERRED_USER` |
| 4096 paires de lignes au maximum, lignes reconnues juste à 256 octets, diagnostics/config au maximum, capture totale juste sous/au-dessus de 3 Mio | Jusqu’à 4096 événements passent si les autres contrôles réussissent; chaque plafond est appliqué et tout dépassement échoue sans troncature. | `DEFERRED_USER` |
| 4096 objets rapport au pire cas déclaré ou un JSON qui dépasse 512 Kio | Le pire cas borné sous 512 Kio passe; dépassement réel échoue sans artefact partiel. | `DEFERRED_USER` |
| Cible source relue ou modifiée, timeout/cap dépassé, ou FFmpeg/filter absent | Hash source reste celui des octets stagés; source non modifiée; échec nettoyé, sans rapport/media partiel. | `DEFERRED_USER` |

## Limites de validation

- J147 ajoute une grille d’acceptation statique uniquement; aucun test exécutable n’est ajouté ou lancé.
- Aucun build, import du projet, installation, runtime, fichier MP4/AAC, binaire FFmpeg/ffprobe, réseau, modèle, téléchargement, API/Vast, SSH ou GPU n’est utilisé.
- La revue ultérieure inspectera le versionnement rétrocompatible, la chaîne de filtres, la concordance time_base, l’appariement cardinalité/ordre, le PTS signé exact, les bornes de journaux et rapport ainsi que les caps. Compatibilité réelle du build FFmpeg et réutilisation comportementale des PTS restent **`DEFERRED_USER`**; la readiness comportementale est **NON ÉVALUÉE**.

## Références primaires

- [Documentation FFmpeg `scdet`](https://ffmpeg.org/ffmpeg-filters.html#scdet)
- [Documentation FFmpeg `showinfo`](https://ffmpeg.org/ffmpeg-filters.html#showinfo)
- [Options FFmpeg `-copyts` et `-start_at_zero`](https://ffmpeg.org/ffmpeg.html#Advanced-options)

Références déjà consultées par l’orchestrateur; aucune recherche réseau n’a été effectuée pendant ce jalon.
