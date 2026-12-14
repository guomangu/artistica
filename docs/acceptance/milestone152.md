# J152 — plan éditorial multi-source

## Revue statique indépendante

**PASS — revue statique** sur le principal `b355ee0` (backend `7960ebf`, DB
`3145fba`, documentation `ca75947`). Le manifeste, les deux schémas, le
handler et les guides/README/BENCHMARKS ont été examinés. Les cardinalités
multi-valuées sont attribuées indépendamment par le runtime; le handler établit
les paires par hashes, sans supposer un appariement par position. Les caps,
ports, formats, formules temporelles et limites de provenance concordent.

La validation comportementale reste **`DEFERRED_USER`**. Aucun test exécutable
n’a été ajouté ou lancé.

## Grille d’acceptation statique

| Critère | État | Revue |
| --- | --- | --- |
| Opération J152 distincte de J151, en direction `package`, avec capability, ports, cardinalités, formats, entrypoint et sortie concordants. | PASS | `video.package.multi-source-scene-transcript-edit-plan` consomme `videos` (2–8), `interval_reports` (2–8), `transcript` (1) et `plan` (1); sortie `report` (1). Le contrat J151 n’est pas modifié. |
| Association vidéo/catalogue non ambiguë malgré les ports multivalués. | PASS | `ArtifactPort` permet les cardinalités min/max; le planner attribue chaque port indépendamment en ordre d’ID et ne forme pas de paires inter-ports. Le handler calcule les hashes exacts des MP4, associe chaque catalogue via son `source_sha256`, compare le hash exact du rapport au plan et exige une bijection. Il refuse les hashes vidéo dupliqués, catalogues en double, paires manquantes/ambigües et comptes divergents. |
| Plan source fermé, versionné et éditable avec sources explicites et `source_index`. | PASS | `owow-multi-source-scene-transcript-edit-plan-v1`, `schema_version=1.0.0`; 2–8 sources indexées par position avec SHA vidéo, SHA catalogue, index flux et time_base; 2–256 entrées explicites. Les candidats sont propres à leur source, réordonnables et réutilisables. Au moins deux sources distinctes doivent être utilisées. |
| Sources et catalogues restent liés par hashes exacts et leurs unités vidéo propres. | PASS | MP4 hachés en flux uniquement; rapports J149 v1.0 validés, chacun lié à son MP4. Stream index, time_base, PTS et bornes restent par source. Les octets J147/J148 ne sont pas relus; leur lignée SHA est héritée par J149. |
| Transcript, segments/mots et ancres sont validés avant publication. | PASS | Handler valide la version et la forme fermée, les temps entiers/non-booléens, bornes/durée, ordre/non-chevauchement segments et mots, confinement au segment, confiance ppm et cumul de 4096 mots. `source_index`, candidate, segment, word/null et bord `start`/`end` sont résolus explicitement. |
| Placements sur une piste unique sans overlap ni dépassement de durée, avec time_base différents. | PASS | Les lignes restent dans l’ordre utilisateur, départs strictement croissants; chaque intervalle J149 complet est utilisé à vitesse source, gaps permis, transitions/overlays hors scope. Pour chaque ligne `i`, le handler calcule en entier `end_scaled_i = timeline_start_ms_i * den_i + duration_pts_i * num_i * 1000`, exige `end_scaled_i <= transcript.duration_ms * den_i`, puis compare le départ suivant à cette fin avec le time_base de la ligne précédente. Aucun flottant ou arrondi ne convertit les PTS. |
| Rapport hash-bound fermé/versionné, sans média, sortie atomique. | PASS | `owow-multi-source-scene-transcript-edit-plan-report-v1` v1.0 contient hashes, sources/flux/time_base/borne, entrées ordonnées, PTS/durée et ancrages/placements résolus. Le JSON complet est borné avant retour; aucun rapport partiel ni écriture de source. Les SHA lient les octets, sans être signatures ni prouver l’authenticité. Sans audio en entrée, ils ne prouvent pas l’origine musicale du transcript. |
| Caps par source et agrégées cohérentes entre code, manifestes, schémas et docs. | PASS | Vidéo ≤128 Mio/source, ≤512 Mio agrégés; J149 ≤256 Kio/source, ≤2 Mio agrégés; transcript ≤1 Mio; plan ≤512 Kio; total input ≤540 540 928 octets; rapport ≤1 Mio. Deux à huit paires, 32 intervalles/catalogue maximum, 2–256 entrées; transcript ≤4096 segments, ≤4096 mots cumulés et ≤359 999 999 ms; offset ±86 400 000 ms. |
| Mémoire, staging et durée déclarés avec portée exacte. | PASS | 256 Mio est une estimation, pas une limite RSS système; staging média = 0. Le délai global de 600 s est vérifié de façon coopérative entre lectures et ne préempte pas un `read()` bloqué. |
| Aucune opération hors du périmètre J152. | PASS | Handler local standard-library; aucun décodage, ffprobe, rendu, coupe, audio, transition, overlay, modèle ou contact Vast. Un futur rendu multi-source devra normaliser dimensions, cadence d’images et couleurs. |

## Scénarios comportementaux réservés

| Scénario | Résultat attendu | État |
| --- | --- | --- |
| 2–8 couples vidéo/catalogue en ordres d’artefacts différents; plan avec indexes de source explicites et candidats réordonnés/répétés | Rapport hash-bound correspondant aux paires, en ordre de montage, avec time_base/PTS source intacts. | `DEFERRED_USER` |
| Hash vidéo/catalogue/transcript/plan périmé, hash source dupliqué, paire absente/ambigüe, JSON dupliqué/malformé ou clé inconnue | Échec fermé, sans rapport partiel ni écriture source. | `DEFERRED_USER` |
| Ancre segment/mot absente, mot hors segment, source_index/candidate invalide, booléen/flottant numérique ou transcript hors ordre/durée/cap | Rejet avant toute sortie. | `DEFERRED_USER` |
| Sources aux time_base différents avec gap, contiguïté exacte, overlap ou fin hors transcript | Arithmétique rationnelle entière par time_base de chaque scène; gaps/contiguïté admis, overlap/dépassement rejetés sans arrondi. | `DEFERRED_USER` |
| Caps exactes et dépassement par fichier/cumul, deadline ou lecteur bloqué | Respect des caps; délai coopératif vérifié entre reads, sans garantie d’interrompre une lecture bloquée. | `DEFERRED_USER` |
| Sources aux dimensions, fréquences ou couleurs divergentes | Les références restent distinctes; normalisation requise par un futur rendu. | `DEFERRED_USER` |

## Limites de validation

- Revue statique seulement : `git diff --check`, parsing des trois JSON et
  analyse AST du handler sans import du projet.
- Aucun test exécutable, build, import/runtime OWOW, média, FFmpeg/ffprobe,
  réseau/API, GPU, modèle/téléchargement, Vast.ai ou SSH n’a été utilisé.
- Aucun aspect comportemental, qualité de montage, synchronisation ou
  correspondance réelle avec l’audio n’est évalué; tout reste
  **`DEFERRED_USER`**.
