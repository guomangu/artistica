# J143 — analyseur de loudness R128 pour AAC ADTS

## Grille d’acceptation statique

| Critère | État statique | Preuve à inspecter après intégration |
| --- | --- | --- |
| L’opération facultative `audio.analyze.aac-adts-loudness-r128` est déclarée en direction `analyze`; elle prend exactement un artefact AAC ADTS autonome et mono, ne produit qu’un rapport JSON versionné et n’émet aucun média audio. | Revue statique requise | Table des handlers et manifeste `examples/plugins/ffmpeg_reference/`. |
| `ffprobe`, lancé uniquement lors de l’appel explicite, confirme le conteneur ADTS brut (`format_name=aac`), un unique flux d’index 0 de type audio et de codec AAC, une durée finie strictement positive et ≤300 s, et un seul canal. Les valeurs de type incorrect, absentes, ambiguës ou hors limite échouent fermement. | Revue statique requise | Validation ffprobe et sélection de flux dans `ffmpeg_reference/plugin.py`. |
| L’entrée AAC ADTS est bornée à 128 MiB. Le staging, le JSON ffprobe, les sorties capturées, le rapport final et la durée de l’opération ont chacun des limites explicites cohérentes entre handler, manifeste et schéma. Un délai unique et explicite couvre staging, ffprobe et FFmpeg; aucun dépassement ne publie de rapport partiel. | Revue statique requise | Constantes et contrôles du handler; caps correspondants dans `adapter.json`; taille maximale du rapport dans le schéma. |
| FFmpeg préinstallé lance `loudnorm` avec `print_format=json` pour mesurer le flux et dirige la sortie média vers le muxer `null`. Les appels restent locaux, à threads bornés, sans installer ou télécharger d’outil; le fichier source est immuable et aucune sortie audio normalisée n’est créée. | Revue statique requise | Arguments du processus et politique d’entrée/sortie; prérequis système dans le manifeste. |
| Le handler extrait et publie uniquement les mesures `input_i`, `input_lra`, `input_tp` et `input_thresh`. Les chaînes décimales sont analysées avec une représentation décimale exacte, sans flottant binaire ni arrondi implicite. `metric_scale: "centi"` représente un centième de l’unité native de chaque mesure : I et threshold en LUFS, LRA en LU, TP en dBTP; ce n’est pas une échelle commune en centi-dB. Les valeurs `-inf` ou explicitement non mesurables deviennent `null`; NaN, infinis non pris en charge, texte invalide ou champs manquants sont refusés. | Revue statique requise | Parseur du rapport FFmpeg et contrat JSON versionné. |
| L’analyse échoue fermement si le rapport manque, contient plusieurs blocs candidats, est tronqué, dépasse son plafond, a des clés dupliquées, une forme inattendue, ou si ffprobe/FFmpeg échoue ou dépasse le délai. La capture de chaque sortie de processus est bornée; aucune sortie partielle n’est rendue. | Revue statique requise | Contrôle d’octets, parsing strict, code de retour, deadline et point de publication du handler. |
| Le schéma JSON Schema Draft 2020-12 du rapport est versionné et fermé, borne les valeurs structurelles et autorise `null` pour les métriques non mesurables. Il ne prétend pas garantir les relations entre mesures, source, durée, sortie FFmpeg ou état de mesurabilité que seul le handler peut vérifier. | Revue statique requise | Nouveau schéma plugin-owned et référence locale depuis `adapter.json`; aucune modification de schéma global. |
| La documentation précise qu’une mesure R128 ne porte pas de jugement subjectif et ne constitue ni une normalisation livrée, ni une correction de mastering. Elle indique que `loudnorm` peut suréchantillonner à 192 kHz pour la mesure true-peak en mode dynamique, selon le comportement documenté de FFmpeg. | Revue documentaire requise | Guides audiovisuels/adapters, README et BENCHMARKS concernés; lien aux sources FFmpeg déjà consultées. |

## Scénarios comportementaux réservés

| Cas à valider ultérieurement | Résultat attendu | État |
| --- | --- | --- |
| AAC ADTS mono valide, durée positive ≤300 s et entrée ≤128 MiB | Un seul rapport JSON versionné contenant les quatre mesures admises, avec les valeurs exactes et unités déclarées; aucun artefact audio. | `DEFERRED_USER` |
| Mauvais conteneur (M4A/MP4), flux absent/dupliqué/non-AAC, multicanal ou durée absente/non finie/hors limite | Rejet avant l’analyse; aucune sortie publiée. | `DEFERRED_USER` |
| Chaque mesure est une décimale valide, `-inf` ou une valeur explicitement non mesurable | Décimales représentées exactement; cas non mesurables encodés `null`, sans NaN/Infinity dans le JSON. | `DEFERRED_USER` |
| Valeur décimale ayant une précision incompatible avec l’échelle déclarée, NaN, +inf, marqueur inconnu, mesure absente ou forme de rapport inattendue | Rejet fermé, sans arrondi silencieux ni sortie partielle. | `DEFERRED_USER` |
| Rapport absent, deux blocs JSON, JSON dupliqué/invalide, stdout/stderr au-delà des plafonds, processus en échec ou délai dépassé | Arrêt/refus borné; aucun rapport incomplet ou média n’est publié. | `DEFERRED_USER` |
| Source de 128 MiB et durée de 300 s, puis dépassement de chacun juste au-delà de sa limite | Le cas à la limite est admis si toutes les autres validations réussissent; le dépassement échoue avant publication. | `DEFERRED_USER` |
| Rapport avec métriques nulles et différentes combinaisons de mesures valides | Schéma fermé valide la forme autorisée; les règles de cohérence entre champs sont vérifiées par le handler. | `DEFERRED_USER` |

## Limites de validation

- J143 ajoute cette grille statique uniquement; aucun test exécutable n’est ajouté ou lancé.
- Aucun build, import du projet, installation, runtime, média/audio ou binaire FFmpeg/ffprobe n’est utilisé. Aucun appel API/Vast, SSH, réseau, modèle, téléchargement ou GPU.
- La revue locale porte sur le handler, le manifeste, le schéma plugin-owned, les caps, la version, les références et la documentation. Les mesures réelles, les limites aux frontières et les délais restent **`DEFERRED_USER`**; la readiness comportementale est **NON ÉVALUÉE**.
