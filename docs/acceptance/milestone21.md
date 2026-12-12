# Grille d’acceptation — Jalon 21

## Portée et statut

Ce jalon ajoute le plugin facultatif `subtitle_reference` en bibliothèque
standard, avec deux conversions explicites entre un sous-ensemble strict de
SubRip/SRT et WebVTT. Il transporte des cues déjà écrits et leur minutage; il
n’interprète ni prose, ni style, ni contenu sémantique.

**Toutes les validations comportementales restent `DEFERRED_USER`.** Ce
document est une grille statique : aucun test automatisé n’est ajouté ou lancé.
Aucun build, installation, import du package OWOW, CLI, runtime, handler,
plugin, conversion de média, téléchargement, modèle IA ou instance VastAI
n’est utilisé pendant le jalon. Seule la lecture statique et `git diff --check`
sont autorisés.

## Contrats

| Opération | Entrée → sortie | Attendu statique | Validation comportementale |
| --- | --- | --- | --- |
| `text.convert.srt-to-webvtt` | Un artefact `text.subtitle_track`, `text/plain`, format `srt` → un artefact `text.subtitle_track`, `text/vtt`, format `webvtt` | Conversion du profil SRT ci-dessous vers le profil WebVTT strict, sans paramètre, sous-processus ni effet de bord. | `DEFERRED_USER` — découverte, consentement plugin et résultat de conversion. |
| `text.convert.webvtt-to-srt` | Un artefact `text.subtitle_track`, `text/vtt`, format `webvtt` → un artefact `text.subtitle_track`, `text/plain`, format `srt` | Conversion du profil WebVTT strict vers le profil SRT, sans paramètre, sous-processus ni effet de bord. `text/plain` est le type générique déclaré pour SRT; aucun MIME spécifique inventé n’est requis. | `DEFERRED_USER` — découverte, consentement plugin et résultat de conversion. |

Pour chaque contrat, la cardinalité est exactement un artefact par port. Les
artefacts de sortie sont nouveaux; la source humaine demeure inchangée. Les
formats `srt` et `webvtt` ainsi que le kind `text.subtitle_track` sont déclarés
explicitement au plugin. Le cache de conversion reste désactivé.

## Texte, entrées et bornes

| Domaine | Attendu statique | Validation comportementale |
| --- | --- | --- |
| Bibliothèque et isolation | Python standard library uniquement. Aucun codec, FFmpeg/ffprobe, subprocess, réseau, GPU, modèle, téléchargement, tempfile ou cache de conversion. | `DEFERRED_USER` — confirmer l’absence de dépendances et d’effets externes. |
| Encodage et fins de ligne | UTF-8 strict; un BOM UTF-8 initial est facultatif et retiré. Nul encodage n’est deviné. LF et CRLF structurels sont acceptés; CR isolé, NUL, tabulation et autres contrôles C0/C1 sont refusés dans le texte. Les sorties sont UTF-8, LF, sans BOM. | `DEFERRED_USER` — encodages mal formés, BOM, chaque fin de ligne et caractère de contrôle. |
| Taille et contenu | Chaque entrée est limitée à 1 MiB. Chaque sortie complète est limitée à 8 MiB et bornée avant d’être exposée. Au plus 4096 cues; texte UTF-8 au plus 16 KiB par cue. | `DEFERRED_USER` — limites exactes, lectures tronquées et refus avant publication. |
| Piste vide | Une entrée SRT vide signifie zéro octet, ou un BOM UTF-8 seul après retrait; une entrée composée uniquement de lignes vides/nouvelles lignes est invalide. Un WebVTT vide doit être exactement `WEBVTT\n\n` après retrait du BOM initial éventuel et normalisation CRLF en LF; des lignes vides supplémentaires sont invalides. La sortie SRT vide fait zéro octet; la sortie WebVTT vide est exactement `WEBVTT\n\n`. | `DEFERRED_USER` — distinction entre fichier vide, BOM seul et lignes vides, normalisation CRLF et octets de sortie exacts. |
| Cues communs | Chaque cue a un début strictement antérieur à sa fin. Les cues sont dans l’ordre et ne se chevauchent pas. Une ligne vide délimite les blocs; un cue contient au moins une ligne de texte non vide. | `DEFERRED_USER` — ordre, chevauchements, limites d’intervalle et texte vide. |
| Horodatages | Format à deux chiffres pour les heures `00`–`99`, deux chiffres pour minutes et secondes `00`–`59`, et exactement trois chiffres de millisecondes. SRT utilise `HH:MM:SS,mmm`; WebVTT utilise `HH:MM:SS.mmm`. Les champs, séparateurs et l’espace exact autour de `-->` suivent le profil strict. | `DEFERRED_USER` — heures hors plage, millisecondes et syntaxe ou précision hors profil. |
| Texte brut | HTML, markup, styles, balises, champs supplémentaires, identifiants/settings WebVTT, blocs STYLE/REGION/NOTE et toute construction non représentable sont refusés, pas supprimés. Les lignes vides dans un corps ne sont pas représentables et sont refusées. | `DEFERRED_USER` — chaque construction hors profil et absence de réécriture silencieuse. |

## Profil SRT

- Les blocs sont séparés par au moins une ligne vide. Chaque bloc contient une
  seule ligne compteur, une ligne temporelle SRT exacte et du texte brut non
  vide; toute ligne ou directive supplémentaire hors profil est refusée.
- Le compteur est un entier décimal ASCII positif et strictement croissant dans
  le document. Des trous sont permis. Les compteurs source ne sont pas
  sémantiques : la sortie WebVTT n’en conserve pas les valeurs.
- La ponctuation de millisecondes est la virgule dans l’entrée SRT. Toute
  sortie SRT canonique est renumérotée consécutivement de `1` à `N`.
- Un ampersand SRT `&` littéral est rendu dans WebVTT par l’entité exacte
  `&amp;`; il n’est pas interprété comme une autre entité ou une directive.

Validation comportementale de chaque règle ci-dessus : **`DEFERRED_USER`**.

## Profil WebVTT

- Le document commence exactement par `WEBVTT`, suivi d’une ligne vide. Aucun
  texte de métadonnées d’en-tête n’est accepté.
- La ligne temporelle utilise le point avant les millisecondes. Les cues sont
  strictement ordonnés et non chevauchants, sans identifiant ni settings.
- L’unique référence de caractère acceptée est `&amp;`, décodée en ampersand
  littéral pour la sortie SRT. Un `&` brut, une référence inconnue ou une
  référence numérique est refusé. Les chevrons `<` et `>` demeurent interdits;
  aucune entité HTML générale n’est décodée.
- Les blocs STYLE, REGION et NOTE, markup, HTML, paramètres de positionnement,
  contrôles et cues vides sont refusés plutôt que supprimés ou aplatis.

Validation comportementale de chaque règle ci-dessus : **`DEFERRED_USER`**.

## Normalisation, pertes et composition

Les conversions préservent les textes du profil et les instants à la
milliseconde. Elles normalisent les conventions lexicales : BOM et fins de
ligne, numéros SRT (y compris les trous), ponctuation virgule/point et
espacement/canonicalisation du conteneur ne sont pas récupérables à l’octet
près. La conversion WebVTT décode seulement `&amp;`; la conversion inverse
réencode tout ampersand SRT sous cette forme. La paire n’est donc pas annoncée
comme réversible bit à bit. Aucun style, positionnement ou champ refusé n’est
silencieusement éliminé.

Le nouveau plugin n’altère pas les contrats ou handlers existants J14 et J20.
Un aller-retour SRT → WebVTT → SRT conserve le texte/cues du profil après
normalisation, mais ne restaure pas les compteurs d’origine ni les octets du
conteneur.

## Revue et validations différées

| Élément à recouper statiquement | Statut comportemental |
| --- | --- |
| Manifeste, package et bindings du handler concordent sur IDs, directions `convert`, formats, kinds, MIME, cardinalités, paramètres, limites, déterminisme et absence de cache. | `DEFERRED_USER` |
| SRT respecte les compteurs décimaux positifs croissants avec trous permis, les blocs, timestamps exacts, texte non vide, ordre et non-chevauchement. | `DEFERRED_USER` |
| WebVTT respecte le profil strict compatible J14; seule l’entité exacte `&amp;` est décodée et tout ampersand brut/référence inconnue est refusé. | `DEFERRED_USER` |
| Entrées/sorties UTF-8 et normalisation, BOM, lignes, contrôles, tailles, nombre de cues et taille de texte sont fail-closed avant exposition de sortie. | `DEFERRED_USER` |
| Les cues/texte profilés survivent aux deux conversions; pertes lexicales et non-réversibilité octet par octet sont décrites; J14/J20 demeurent inchangés. | `DEFERRED_USER` |

Aucune validation comportementale ou automatisée n’est marquée réussie. La
revue de cette grille et le contrôle Git statique ne vérifient ni les résultats
de conversion ni l’intégration réelle dans le runtime.

## Références de conception

Le benchmark et les références officielles (Library of Congress pour SubRip,
W3C pour WebVTT, projet `pycaption` et sa licence Apache-2.0) sont consignés
dans `ROADMAP.md`. Ils servent uniquement à comparer le format, la portée et
les modèles de lecture/écriture; aucun code, texte, asset ou dépendance n’est
repris.
