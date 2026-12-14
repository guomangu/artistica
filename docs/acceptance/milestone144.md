# J144 — profils stéréo, hash source et version du rapport R128

## Grille d’acceptation statique

| Critère | État statique | Preuve à inspecter après intégration |
| --- | --- | --- |
| L’opération `audio.analyze.aac-adts-loudness-r128` accepte toujours un seul flux AAC ADTS autonome; le profil canal est strictement mono ou stéréo, avec `ffprobe channels` égal à 1 ou 2. Les valeurs absentes, booléennes, non entières, 0 ou supérieures à 2 sont refusées. | Revue statique requise | Validation ADTS/AAC et nombre de canaux dans `ffmpeg_reference/plugin.py`, caps du manifeste. |
| Le filtre est invoqué explicitement avec `loudnorm=dual_mono=false:print_format=json`. En particulier, une source mono ne reçoit pas de compensation dual-mono. Aucun fichier audio filtré n’est émis; le signal part vers le muxer `null`. | Revue statique requise | Arguments FFmpeg du handler et notes du manifeste/guides. |
| SHA-256 est calculé sur tous les octets source exacts dans la même boucle qui les copie vers le fichier temporaire de staging. Aucun second passage ni relecture du média n’est requis pour l’empreinte; le fichier original n’est jamais écrit. | Revue statique requise | Mise à jour du digest à chaque chunk lu pendant le staging et absence de chemin de relecture de la source. |
| Le producteur émet un rapport `schema_version: "1.1.0"`, ajoute `source_sha256` (64 caractères hexadécimaux minuscules) et `channels` (entier 1 ou 2), et conserve `source_duration_seconds`, `metric_scale: "centi"`, les quatre métriques d’entrée et tous les caps de J143. La valeur de hash correspond aux octets reçus, et `channels` correspond au flux mesuré. | Revue statique requise | Construction et sérialisation du rapport, métadonnées ffprobe, schéma et manifeste. |
| Le schéma plugin-owned Draft 2020-12 reste fermé et accepte les anciens rapports historiques v1.0.0 sans `source_sha256` ni `channels`; il accepte v1.1.0 seulement avec les deux nouveaux champs de types et plages exacts. Les autres clés sont refusées pour les deux versions; structures, métriques, plages, null et unités restent conformes à J143. | Revue statique requise | Conditions par version dans `aac-adts-loudness-r128-report.schema.json`; références du manifeste. |
| Le schéma exprime la structure versionnée, les clés, types, constantes et plages, sans prétendre vérifier la correspondance du hash aux octets source, celle de `channels` au flux ffprobe ou les relations entre source et mesures. Ces préconditions restent du ressort du handler. | Revue statique requise | Description du schéma et contrôles runtime du handler, sans modifier les schémas globaux. |
| Les plafonds et mesures de J143 restent cohérents : source/staging ≤128 MiB, durée positive ≤300 s, JSON ffprobe ≤1 MiB, sortie combinée FFmpeg ≤64 KiB, rapport ≤4096 bytes, 1 thread, délai global 600 s; métriques inchangées en centi-unités de leurs unités natives, `-inf`/`N/A` vers `null`. Aucune erreur ou limite dépassée ne publie de rapport partiel. | Revue statique requise | Constantes et chemins d’erreur du handler, champs du manifeste et limites du schéma. |
| La documentation distingue le rapport historique v1.0.0 et le producteur v1.1.0, documente mono/stéréo et l’empreinte SHA-256 exacte, et précise qu’en mode mono `dual_mono=false` signifie absence de compensation dual-mono. Aucun résultat de mastering n’est promis. | Revue documentaire requise | Guides audiovisuel/adapters, README, BENCHMARKS concernés. |

## Scénarios comportementaux réservés

| Cas à valider ultérieurement | Résultat attendu | État |
| --- | --- | --- |
| AAC ADTS mono ou stéréo avec un flux valide, taille ≤128 MiB et durée finie positive ≤300 s | Rapport v1.1.0 unique; `channels` indique 1 ou 2; aucun artefact audio. | `DEFERRED_USER` |
| Source multicanal (>2), sans canal, `channels=0`, mauvais conteneur, flux absent/dupliqué/non-AAC ou durée non valide | Rejet fermé sans rapport. | `DEFERRED_USER` |
| Hash de la source, y compris octets nuls, dérivé pendant le staging d’une source composée de plusieurs chunks | `source_sha256` égale le SHA-256 des octets exacts et la source n’est pas relue ni modifiée. | `DEFERRED_USER` |
| Rapport v1.0.0 historique avec uniquement les champs antérieurs | Accepté par le schéma fermé; les champs `source_sha256` et `channels` restent absents. | `DEFERRED_USER` |
| Rapport v1.1.0 avec hash et canaux valides; puis champs manquants, hash mal formé, canal hors plage ou clé inconnue | Seule la forme v1.1 complète et fermée est acceptée. | `DEFERRED_USER` |
| `loudnorm=dual_mono=false:print_format=json` pour une entrée mono et une entrée stéréo | Paramètre explicite transmis; l’entrée mono n’est pas compensée comme dual-mono. | `DEFERRED_USER` |
| Métriques, nulls, échelle centi, durée, JSON/processus et chacune des limites à la borne puis au-delà | Même calcul exact et mêmes plafonds qu’en J143; échec sans sortie partielle au dépassement. | `DEFERRED_USER` |

## Limites de validation

- J144 ajoute une grille d’acceptation statique uniquement; aucun test exécutable n’est ajouté ou lancé.
- Aucun build, import, installation, runtime, média/audio, binaire FFmpeg/ffprobe, réseau, API/Vast, SSH, modèle, téléchargement ou GPU n’est utilisé.
- La revue locale porte sur l’extension de canaux, le hash au staging, le rapport v1.1.0, la lecture historique v1.0.0, les caps et les références. Compatibilité comportementale, mesures réelles et fidélité du hash restent **`DEFERRED_USER`**; la readiness est **NON ÉVALUÉE**.
