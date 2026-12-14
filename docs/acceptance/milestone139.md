# J139 — schéma du rapport de signal PCM16

## Grille d’acceptation statique

| Critère | État statique | Preuve à inspecter après intégration |
| --- | --- | --- |
| Le plugin fournit un schéma JSON Schema Draft 2020-12 versionné et fermé pour le format `owow-pcm16-signal-report-v1` et le profil `owow.pcm16-wav-signal-report.v1`. La référence de schéma est plugin-owned et déclarée par le manifeste; aucun schéma global, validateur central ou runtime n’est modifié. | Revue statique requise | Schéma à côté de `examples/plugins/pcm_wav_reference/adapter.json`; `report_schema_path` ou référence équivalente du manifeste; diff limité au plugin. |
| L’objet racine exige exactement `schema_version`, `profile`, `sample_format`, `sample_rate`, `channels`, `frame_count`, `window_frames`, `scale`, `global_metrics` et `windows`. Les objets racine, métrique et fenêtre refusent les propriétés supplémentaires. | Revue statique requise | `required`, `properties` et `additionalProperties: false` dans chaque définition d’objet du schéma; champs réellement émis dans `_signal_report`. |
| Les constantes émises sont `schema_version = "1.0.0"`, `profile = "owow.pcm16-wav-signal-report.v1"`, `sample_format = "pcm-s16le"` et `scale = 1000000`. Les autres champs racine ont des types et des plages compatibles avec le writer et le profil PCM16. | Revue statique requise | Constantes du writer et `properties` du schéma. |
| `sample_rate` est un entier compris entre 8000 et 48000; `channels` est l’entier 1 ou 2; `frame_count` est un entier positif borné structurellement à 1 440 000; `window_frames` est un entier borné à la plage de fréquence; `global_metrics` contient de 1 à 2 objets métriques; `windows` contient de 1 à 30 objets. | Revue statique requise | Bornes `minimum`/`maximum`, `enum`, `minItems`/`maxItems`; constantes J12 et `_signal_report`. |
| Une métrique contient exactement `channel_index`, `sample_count`, `peak_abs_sample`, `peak_full_scale_ppm`, `rms_full_scale_ppm`, `dc_offset_full_scale_ppm` et `full_scale_sample_count`. Les champs sont des entiers dans les plages observées : index de canal 0–1, compte 1–1 440 000, crête absolue 0–32768, crête/RMS ppm 0–1 000 000, offset DC ppm −1 000 000–1 000 000 et compte pleine échelle 0–1 440 000. | Revue statique requise | `$defs` métrique, writer `_signal_metrics` et constantes de limites. |
| Une fenêtre contient exactement `window_index`, `frame_start`, `frame_end_exclusive` et `metrics_by_channel`. Ses index et bornes sont des entiers limités à 0–29 et 0–1 440 000; `metrics_by_channel` contient de 1 à 2 métriques. | Revue statique requise | `$defs` fenêtre; assemblage `windows` et limites d’exécution du writer. |
| Les tableaux de canaux et de fenêtres ont des limites locales exprimées par `maxItems`; le schéma borne aussi les objets `metrics_by_channel`. Le rapport sérialisé conserve le plafond manifesté de 16 KiB. | Revue statique requise | Schéma; `report_maximum_bytes` et sérialisation JSON du manifeste/handler. |
| Les relations qui dépendent de plusieurs champs sont décrites séparément comme invariants sémantiques, sans prétendre qu’elles sont garanties par le seul schéma : `frame_count <= sample_rate × 30`; `window_frames = sample_rate`; longueur globale par canal égale à `channels`; nombre de fenêtres égale au plafond de `frame_count / sample_rate`; indices séquentiels; intervalles contigus, demi-ouverts et couvrant `[0, frame_count)`; chaque liste métrique suit le nombre et l’index des canaux; `sample_count` correspond au nombre de frames; compte pleine échelle inférieur ou égal au nombre d’échantillons; formules et arrondis des métriques cohérents entre global et fenêtres. | Revue statique requise | Descriptions du schéma/manifeste et guide; fonctions `_signal_report` et `_signal_metrics`. |
| Le schéma décrit la forme structurelle seulement. Il n’introduit aucun champ absent de la sortie du writer et le format du rapport, l’opération et les octets produits ne sont pas modifiés par J139. | Revue statique requise | Diff du handler absent; comparaison champs writer ↔ schéma ↔ manifeste. |

## Scénarios comportementaux réservés

| Cas à valider ultérieurement | Résultat attendu | État |
| --- | --- | --- |
| Un rapport mono et un rapport stéréo conformes au writer | Les schémas acceptent les formes structurelles et les métriques par canal correspondantes. | `DEFERRED_USER` |
| `sample_rate`, `channels`, constantes de version/profil/format/scale et métriques aux bornes, puis juste hors bornes | Les valeurs conformes sont acceptées; valeurs ou types hors schéma sont refusés. | `DEFERRED_USER` |
| Tableaux `global_metrics`, `windows` et `metrics_by_channel` vides, à leur maximum, ou au-delà | Les limites locales du schéma s’appliquent; les contraintes dépendant de `channels` ou `frame_count` restent au validateur sémantique du rapport. | `DEFERRED_USER` |
| `frame_count` incompatible avec `sample_rate`, `window_frames`, les bornes ou le nombre de fenêtres | Le contrôle inter-champs refuse le rapport; le JSON Schema ne prétend pas résoudre ces relations. | `DEFERRED_USER` |
| Fenêtres inversées, dupliquées, disjointes, chevauchantes, d’index non séquentiel, ou ne couvrant pas toute la durée | Le contrôle sémantique attend des intervalles contigus, ordonnés et demi-ouverts couvrant exactement `[0, frame_count)`. | `DEFERRED_USER` |
| `channel_index`, `sample_count` ou `full_scale_sample_count` incohérents entre eux, avec le nombre de canaux ou avec la largeur d’une fenêtre | Le validateur inter-champs vérifie les index, comptes et relations décrits; les seules plages du schéma ne certifient pas leur cohérence. | `DEFERRED_USER` |
| Métriques globales/fenêtrées qui ne correspondent pas aux formules et règles d’arrondi déclarées | La validation opérationnelle les refuse; le schéma structurel n’exprime pas les formules arithmétiques. | `DEFERRED_USER` |
| Sérialisation d’un rapport atteignant ou dépassant 16 KiB | Un rapport jusqu’au plafond est conservé; un dépassement échoue sans rapport tronqué ou partiel. | `DEFERRED_USER` |

## Limites de validation

- J139 porte sur une revue statique du schéma, du manifeste, du guide et des champs réellement émis par le writer.
- Aucun test automatisé exécutable n’est ajouté ou lancé. Aucun build, import du projet, installation ou runtime n’est exécuté.
- Aucun média ou fichier audio n’est lu; aucun outil audio/vidéo, FFmpeg/ffprobe, API/Vast.ai, SSH, réseau, modèle, téléchargement ou GPU n’est utilisé.
- Les relations inter-champs, la validation comportementale, les limites réelles de sérialisation et la compatibilité des consommateurs restent **`DEFERRED_USER`**. La readiness globale est **NON ÉVALUÉE**.
