# Grille d’acceptation — Jalon 20

## Portée et statut

Ce jalon ajoute au plugin FFmpeg facultatif l’opération
`video.synthesize.webvtt-to-burned-mp4`. Elle crée une vidéo silencieuse à
fond noir uni et y grave les cues WebVTT, tout en conservant une piste de
sous-titres MP4 `mov_text` réutilisable par l’opération J14. Il s’agit d’une
transformation de présentation de texte horodaté, pas d’une génération de
contenu vidéo sémantique.

**Toutes les validations comportementales restent `DEFERRED_USER`.** Cette
grille est documentaire : aucun test automatisé n’est ajouté ou lancé. Aucun
build, installation, import du package OWOW, commande CLI, runtime, handler,
plugin, FFmpeg/ffprobe, média, téléchargement, modèle IA ou instance VastAI
n’est utilisé pendant le jalon. Seule la revue statique est permise; `git diff
--check` est la vérification Git autorisée.

## Contrat et consentement

| Domaine | Attendu statique | Validation comportementale |
| --- | --- | --- |
| Opération | Le manifeste et le handler déclarent le même identifiant `video.synthesize.webvtt-to-burned-mp4`, les ports/format WebVTT et MP4, cardinalités, paramètres, limites, prérequis, pertes, coûts, déterminisme et binding. L’opération existante et ses contrats J9/J13/J14 restent inchangés. | `DEFERRED_USER` — découverte, planification, consentement plugin et invocation explicite. |
| Activation | Plugin facultatif, consentement explicite lié à son empreinte et exécution explicite. Aucune découverte, prévisualisation ou planification ne charge le plugin ni ne lance un outil système. L’opération exige aussi l’approbation par opération déclarée. | `DEFERRED_USER` — absence de chargement implicite et refus sans consentement/approbation. |
| Cache | Cache désactivé tant que FFmpeg, ses codecs et leur environnement ne sont pas fingerprintés de façon complète. | `DEFERRED_USER` — aucune réutilisation de cache revendiquée. |
| Dépendances | Aucune dépendance Python média, aucun réseau/GPU, modèle ou téléchargement. FFmpeg et ffprobe doivent déjà être présents au moment de l’exécution ultérieure. | `DEFERRED_USER` — comportement avec outils ou capacités absents. |

## Entrée WebVTT et durée

| Domaine | Attendu statique | Validation comportementale |
| --- | --- | --- |
| Profil d’entrée | Accepter seulement le profil strict J14 : WebVTT UTF-8, fichier ≤1 Mio, ≤4096 cues, cues texte simples sans STYLE/REGION/NOTE, identifiants, settings ni markup, avec timestamps et ordre/non-chevauchement conformes. J20 applique en plus un profil strict de burn-in : rejeter `{`, `}` et `\` dans le texte de chaque cue afin d’exclure les directives ASS (par ex. `\N` et `{\an8}`); ne pas les supprimer ni les réécrire. Cette restriction est propre au burn-in J20 et ne modifie pas les opérations J14. Refuser une entrée invalide, ambiguë, vide ou sans cue. | `DEFERRED_USER` — encodages, syntaxe, limites, caractères ASS, cues zéro et cas hors profil. |
| Durée vidéo | Déduire la durée du dernier cue. Arrondir vers le haut à une image entière à 24 fps : `frames = ceil(last_cue_end_ms × 24 / 1000)` et `duration = frames / 24`. Exiger 1 à 720 images incluses, donc une durée vidéo ≤30 s; refuser avant tout sous-processus si le dernier cue dépasse ce profil. Indépendamment de cet arrondi global, chaque cue doit couvrir au moins un PTS vidéo : `ceil(start_ms × 24 / 1000) < ceil(end_ms × 24 / 1000)`; rejeter avant sous-processus tout cue qui ne couvre aucune image. | `DEFERRED_USER` — arrondi de durée, PTS par cue, dernière image et dépassements. |
| Données de cue | Le texte est transmis comme entrée WebVTT aux outils après validation; aucun texte utilisateur n’est interpolé dans un filtre, une commande shell ou un chemin. | `DEFERRED_USER` — Unicode, ponctuation et neutralisation des métacaractères. |

## Vidéo et piste de sous-titres

| Domaine | Attendu statique | Validation comportementale |
| --- | --- | --- |
| Image | Produire une seule piste vidéo 640×360, 24 fps, fond noir uni; aucune image d’entrée, génération d’images ou autre contenu visuel n’est prétendu. | `DEFERRED_USER` — dimensions, cadence, durée et fond rendu. |
| Audio | L’opération ne prend pas d’audio et ne crée aucune piste audio. | `DEFERRED_USER` — absence de piste audio dans le résultat. |
| Cues brûlés | Utiliser le filtre `subtitles` compilé avec libass, avec le nom fixe et relatif `captions.vtt` dans le répertoire temporaire de staging. Le filtre ne reçoit ni chemin source utilisateur ni texte de cue interpolé dans son graphe. Le staging est le `cwd` du processus. | `DEFERRED_USER` — configuration sûre du filtre et rendu effectif. |
| Cues extractibles | Conserver en parallèle une piste MP4 `mov_text` contenant les cues afin que le profil d’extraction J14 puisse les relire. | `DEFERRED_USER` — sélection/extraction et conservation temporelle des cues. |
| Encodeur et pertes | Employer l’encodeur natif FFmpeg `mpeg4` (MPEG-4 Part 2) avec perte; ne pas substituer implicitement libx264 ni déclarer une conservation visuelle sans perte. | `DEFERRED_USER` — disponibilité de l’encodeur et lisibilité par les outils compatibles. |

## Capacités et ressources

| Domaine | Attendu statique | Validation comportementale |
| --- | --- | --- |
| Préflight | À l’invocation seulement, vérifier les capacités nécessaires avec des sorties de préflight bornées à 1 Mio : le périphérique d’entrée `lavfi` via `-devices`; les filtres `color` et `subtitles` via `-filters`, avec `subtitles` compilé avec libass; les encodeurs `mpeg4` et `mov_text`; et le muxer `mp4`. Si une capacité manque, échouer sans publier d’artefact. Aucun `fc-match` ni utilitaire de police n’est requis. | `DEFERRED_USER` — capacités présentes/absentes, erreurs et absence de publication. |
| Polices | Le préflight n’atteste pas qu’un fournisseur de polices local ou les glyphes nécessaires sont disponibles. Si le provider local manque, l’initialisation effective du filtre peut échouer pendant le rendu, avant toute publication. La sélection de police, le fallback et la couverture de glyphes dépendent du système et ne sont pas garantis. | `DEFERRED_USER` — rendu sur les polices locales; aucune couverture n’est revendiquée. |
| Taille et staging | Limite de sortie MP4 ≤63 Mio et WebVTT temporaire ≤1 Mio, soit un budget temporaire agrégé ≤64 Mio. Appliquer le plafond pendant la production. Stager et valider entièrement le MP4 avant d’exposer le moindre chunk d’artefact; erreur, timeout ou sortie incomplète ne publie aucune sortie partielle. | `DEFERRED_USER` — plafonds exacts, dépassement et absence de publication partielle. |
| Processus | Un thread, deadline de 60 s vérifiée entre opérations/chunks et autour des sous-processus; arguments séparés sans shell, protocoles limités à `file,pipe`, environnement restreint. ffprobe doit confirmer que le flux vidéo a l’index global 0 et que le flux `mov_text` a l’index global 1; `format.duration` et la durée du flux vidéo doivent chacune correspondre à la durée calculée en frames à ±0,001 s, et couvrir le dernier cue. Tout MP4 produit est vérifié structurellement puis sondé par ffprobe avant retour. | `DEFERRED_USER` — argv, protocole, délais, indices globaux, durée et validation du MP4. |
| Garanties | Les limites CPU et mémoire sont des plafonds/estimations applicatifs, pas une sandbox ni une garantie dure de CPU/RSS. Un appel de lecteur ou une opération locale bloquée par le système peut ne pas être interrompu par la deadline in-process. | `DEFERRED_USER` — aucune garantie de confinement dur n’est annoncée. |

## Pertes et limites

- L’image est un fond noir fixe; l’opération ne reconstruit pas une scène, des
  images, une narration ou une intention à partir du texte.
- Le rendu visible dépend de libass, du fournisseur de polices et des polices
  installées; le fallback et les glyphes couverts peuvent varier d’un système
  à l’autre.
- L’encodage vidéo MPEG-4 Part 2 est avec perte. Le texte temporel est aussi
  stocké dans `mov_text`, mais cela ne garantit pas la récupération bit à bit
  des octets WebVTT d’origine.
- La sortie est silencieuse et n’a pas de pistes audio.
- Un plugin FFmpeg in-process n’est pas une sandbox. Le préflight de capacités
  ne garantit ni la disponibilité des polices ni l’interruption d’une E/S
  locale bloquée.

## Revue statique et validations différées

| Élément à recouper sur les fichiers intégrés | Statut comportemental |
| --- | --- |
| Manifeste, handler, documentation et grille concordent sur l’identifiant, les ports, les caps, le format, la cadence, l’encodeur, les pertes et les prérequis. | `DEFERRED_USER` |
| Parser WebVTT J14 strict, zéro cue refusé; en plus, le burn-in J20 rejette `{`, `}` et `\` sans modifier les opérations d’extraction/mux J14; formule de durée arrondie à 24 fps, plafond de 720 images et condition PTS par cue `ceil(start_ms × 24 / 1000) < ceil(end_ms × 24 / 1000)` appliqués avant sous-processus. | `DEFERRED_USER` |
| Filtre limité au fichier relatif fixe dans le staging; aucun chemin ou texte arbitraire interpolé; capacités `lavfi`, `color`, `subtitles`/libass, encodeurs `mpeg4`/`mov_text` et muxer `mp4` vérifiées à l’invocation par préflight borné. | `DEFERRED_USER` |
| Fond noir 640×360 à 24 fps, silencieux, cues brûlés et piste `mov_text`; ffprobe confirme vidéo à l’index global 0, `mov_text` à l’index global 1, `format.duration` et durée vidéo à ±0,001 s de la durée arrondie et couverture du dernier cue; fichier complet contrôlé avant toute publication. | `DEFERRED_USER` |
| Budgets WebVTT/MP4 temporaires agrégés, délai, threads, protocoles et limites de confinement décrits sans promesse de sandbox. | `DEFERRED_USER` |
| Consentement plugin, approbation par opération et cache désactivé en l’absence d’empreinte complète. | `DEFERRED_USER` |

La revue de cette grille et les contrôles Git statiques ne valident ni le
schéma, ni l’intégration réelle FFmpeg/libass, ni le rendu, ni les budgets. Aucune
validation comportementale n’est marquée réussie.

## Références

Le plugin s’appuie conceptuellement sur la documentation officielle FFmpeg
pour les [filtres et options](https://ffmpeg.org/ffmpeg.html), les
[formats/muxers](https://ffmpeg.org/ffmpeg-formats.html) et les
[conditions de licence variables selon le build](https://ffmpeg.org/legal.html).
Aucun code, binaire ou asset FFmpeg n’est repris ou distribué.

## Statut de validation

Toutes les validations fonctionnelles, de rendu, d’interopérabilité, de
ressources et de sécurité opérationnelle restent **`DEFERRED_USER`**. Aucun
test, build, installation, import OWOW, CLI, runtime, handler, plugin,
FFmpeg/ffprobe ou média n’a été exécuté pendant ce jalon.
