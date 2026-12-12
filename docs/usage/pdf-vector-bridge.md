# Pont PDF vectoriel ↔ primitives JSON (Jalon 28)

Le plugin facultatif `examples/plugins/pdf_vector_reference/` ajoute un
parcours déterministe entre une scène 2D canonique et une page PDF 1.7 à une
seule page. Il utilise uniquement la bibliothèque standard de Python : aucune
dépendance, commande externe, connexion réseau ou ressource graphique n'est
nécessaire. Le plugin n'interprète pas le dessin et ne rend pas les pixels.

## Contrats et formats

| Opération | Entrée → sortie | Résultat |
| --- | --- | --- |
| `scene2d.synthesize.primitives-to-pdf` | `scene` (`svg_primitive_spec`, `application/json`, `json`) → `pdf` (`document`, `application/pdf`, `pdf-1.7-owow-vector-v1`) | Valide l'IR et produit une page vectorielle PDF canonique. |
| `scene2d.analyze.pdf-to-primitives` | `pdf` (`document`, `application/pdf`, `pdf-1.7-owow-vector-v1`) → `scene` (`svg_primitive_spec`, `application/json`, `json`) | Reconstruit l'IR uniquement depuis un PDF exact du profil canonique produit par ce plugin. |

Le payload JSON conserve la forme native
`{"width": nombre, "height": nombre, "elements": [...]}`. Chaque forme est
`{"type": ..., "attributes": ...}`. Le plugin accepte `rect`, `circle`,
`ellipse`, `line`, `polygon` et `polyline`, y compris les polylignes et
polygones issus de l'aplatissement J27. L'ordre des éléments est préservé.
Les chemins courbes ont déjà été approximés par J27; le plugin PDF ne les
reconstruit pas en commandes Bézier SVG.

## Projection sur la page

Une unité de la scène vaut un point PDF. La page conserve les dimensions
`width` et `height` de l'IR, sans déduction de DPI, d'unité physique ou
d'échelle d'impression; chaque dimension doit être positive et ne pas dépasser
14 400 points. L'origine SVG en haut à gauche est projetée dans le
repère PDF en bas à gauche; l'ordre des formes reste celui de `elements`.

Les couleurs admises sont `black`, `white`, `red`, `green`, `blue`, `none` et
`#RRGGBB` avec chiffres hexadécimaux en majuscules ou minuscules. La casse du
token `#RRGGBB` est conservée dans l'IR retournée; les deux graphies désignent
la même couleur dans la page PDF. Si `fill` est absent, il vaut `black`; si
`stroke` est absent, il vaut `none`. `stroke-width`, lorsqu'il est présent,
doit être un nombre positif fini. Si un trait est présent sans `stroke-width`,
son épaisseur vaut une unité utilisateur, soit un point PDF. Un trait `none`
ou un remplissage `none` reste absent du dessin; une forme sans remplissage ni
trait ne produit aucune marque visible. Le profil est opaque : `opacity` est
absent ou égal à `1`.

## Profil et plafonds

L'entrée JSON est limitée à 8 Mio, à 1 000 formes et à 10 000 paires de points
polygon/polyline agrégées. Les coordonnées et dimensions doivent être finies,
strictement positives quand elles définissent une taille, et d'une valeur
absolue au plus égale à 1 000 000; `stroke-width` respecte la même borne. La
page PDF et sa sortie sont elles aussi plafonnées à 8 Mio. Le fichier contient
exactement cinq objets indirects : catalogue, arborescence des pages, page,
flux de contenu et informations du profil.

Le lecteur inverse n'est pas un lecteur PDF général : il vérifie le marqueur
et le payload du profil, reconstruit le PDF canonique, puis exige l'égalité
des octets avant de restituer l'IR. Il refuse les PDF modifiés ou créés par
un autre outil, même si leur dessin semble visuellement identique. Ce contrôle
ne constitue ni une validation PDF/A ou PDF/UA, ni une garantie de conformité
à une chaîne d'impression ou à un procédé industriel.

Les cercles et ellipses sont écrits comme quatre courbes cubiques de Bézier
avec l'approximation standard κ=0,5522847498307936; leur contour PDF est donc
approché, alors que le payload du profil permet de restituer les paramètres
circulaires d'origine dans l'IR.

Le profil refuse notamment les PDF arbitraires, les pages multiples, le
texte, les images, les gradients, les motifs, les transformations, les
masques, la transparence (`opacity` différente de 1 et `transparent`), les
rectangles arrondis (`rx`/`ry` non nuls), les couleurs hors liste et toute
primitive, clé ou construction inconnue. Les contenus hors profil échouent;
ils ne sont ni ignorés ni convertis silencieusement. La sérialisation PDF ne
conserve pas les octets, métadonnées ni choix lexicaux d'un autre document;
la réversibilité couvre seulement l'IR canonique accepté par ce plugin.

## Profil J29 : annotations textuelles

J29 ajoute deux opérations au même plugin sans modifier les contrats ou les
octets du profil J28. Le nouveau format
`pdf-1.7-owow-annotated-vector-v1` contient une page PDF 1.7 vectorielle et
des labels texte positionnés. Le trajet prend deux artefacts JSON en entrée :

| Opération | Entrée → sortie | Résultat |
| --- | --- | --- |
| `scene2d.synthesize.annotated-primitives-to-pdf` | `scene` (`svg_primitive_spec`, format `json`) + `annotations` (`pdf_text_annotations`, format `pdf-text-annotations-v1`) → `pdf` (`document`, format `pdf-1.7-owow-annotated-vector-v1`) | Dessine la scène J28 puis les labels, dans l'ordre fourni. |
| `scene2d.analyze.pdf-to-annotated-primitives` | `pdf` (`document`, format `pdf-1.7-owow-annotated-vector-v1`) → `scene` (`svg_primitive_spec`, format `json`) + `annotations` (`pdf_text_annotations`, format `pdf-text-annotations-v1`) | Restitue ces deux artefacts seulement depuis un PDF exact du profil J29. |

L'artefact d'annotations a exactement cette structure racine :

```json
{"labels":[{"x":24,"y":24,"text":"Repère A","font_size":10}]}
```

Chaque label fournit `x`, `y`, `text` et `font_size`, avec `color` facultatif.
`color` accepte les couleurs visibles de J28 (`black`, `white`, `red`,
`green`, `blue` et `#RRGGBB`) et vaut `black` quand il est absent; `none` est
refusé pour un label texte.
L'origine des coordonnées JSON est en haut à gauche; `x` place le début du
texte et `y` sa ligne de base. Le PDF place chaque label horizontalement, à
gauche, après toutes les formes de la scène, dans l'ordre de `labels`.

Le texte est encodé en CP1252/WinAnsi et rendu par la police Type 1 standard
Helvetica, sans police embarquée. Un caractère non représentable, un texte
vide, un caractère Unicode de contrôle (`Cc`), de formatage invisible (`Cf`),
un substitut (`Cs`) ou un retour à la ligne provoque le refus du document.
Les plafonds sont de 256 labels, 65 536 octets CP1252 agrégés,
8 Mio par artefact JSON et 8 Mio pour le PDF. `x`/`y` doivent être finis et
compris entre −1 000 000 et 1 000 000; la taille de police va de 1 à 72 points.
La page unique et ses dimensions suivent le même profil J28.

Le texte reste limité à des labels d'une seule ligne : pas de retour à la
ligne automatique, de paragraphes, de tableaux, de rotation, d'alignement
autre qu'à gauche, de polices embarquées ni de couverture Unicode complète.
Le lecteur inverse accepte uniquement le PDF J29 canonique, vérifie le
payload scène+annotations et reconstruit le fichier complet avant de comparer
chaque octet. Il ne lit pas les PDF arbitraires. J29 ne revendique ni
accessibilité balisée, ni PDF/A ou PDF/UA, ni conformité à un procédé
d'impression.

## Découverte et activation explicite

Le manifeste est
`examples/plugins/pdf_vector_reference/adapter.json`; son entrypoint Python
est `pdf_vector_reference.plugin:handlers`. La découverte et l'inspection
lisent le manifeste sans charger son code. Pour obtenir son fingerprint, lance
l'inspection explicite :

```bash
python -m owow --project PATH plugin inspect --manifest examples/plugins/pdf_vector_reference/adapter.json
```

Après consentement à son fingerprint, active le plugin et fournis le manifeste
avec son digest à chaque invocation `run` ou `resume`, comme décrit dans
[Utiliser OWOW](operator.md). Le consentement ne persiste pas entre deux
processus; chaque invocation doit activer explicitement les plugins qu'elle
utilise. Aucun paquet PDF n'est installé ou téléchargé.

## Références et validation

Le profil s'appuie sur le standard documentaire
[PDF Association — ISO 32000-1, PDF 1.7](https://pdfa.org/resource/iso-32000-1).
[pypdf](https://github.com/py-pdf/pypdf), bibliothèque PDF Python sous
licence BSD-3-Clause, sert de comparaison de capacité uniquement. Aucune
partie de son code ou de son texte n'est reprise, et aucune dépendance n'est
ajoutée.

La revue de code et de documentation est statique. Aucun test, build, import,
handler, export PDF, analyse PDF ou rendu n'a été exécuté pour J28. Les
validations comportementales et visuelles restent
**`DEFERRED_USER`** jusqu'à une demande ultérieure de l'utilisateur.

Pour J29, la génération et l'analyse PDF, le rendu des glyphes, la
composition du graphe et l'interopérabilité restent également
**`DEFERRED_USER`**. Les références comparées sont
[PDF Association — ISO 32000-1](https://pdfa.org/resource/iso-32000-1),
[ReportLab — API texte et graphiques](https://docs.reportlab.com/reportlab/userguide/ch2_graphics/)
et sa [licence BSD](https://docs.reportlab.com/developerfaqs/), ainsi que
[fpdf2 — fonctionnalités](https://github.com/py-pdf/fpdf2/blob/master/docs/index.md)
et sa [licence LGPL-3](https://github.com/py-pdf/fpdf2/blob/master/LICENSE).
Le format PDF décrit ses polices Type 1 standard et codages simples dans la
[référence Adobe PDF 1.7](https://opensource.adobe.com/dc-acrobat-sdk-docs/standards/pdfstandards/pdf/PDF32000_2008.pdf).
Ces sources servent de benchmark seulement : aucun code, texte ou asset n'est
repris et aucune dépendance n'est ajoutée.
