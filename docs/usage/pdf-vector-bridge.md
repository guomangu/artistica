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

## Profil J30 : dossier vectoriel multipage borné

J30 ajoute au plugin deux opérations distinctes des profils J28 et J29. Le
format PDF `pdf-1.7-owow-multipage-vector-v1` contient de 2 à 32 pages PDF 1.7
ordonnées. L'artefact d'entrée et de sortie JSON a le kind
`pdf_vector_document_spec` et le format `pdf-vector-document-v1` : sa racine
contient exactement la clé `pages`, une liste de pages dont chaque objet a
exactement les clés `scene` et `annotations`.

| Opération | Entrée → sortie | Résultat |
| --- | --- | --- |
| `scene2d.synthesize.multipage-vector-to-pdf` | `document` (`pdf_vector_document_spec`, `application/json`, `pdf-vector-document-v1`) → `pdf` (`document`, `application/pdf`, `pdf-1.7-owow-multipage-vector-v1`) | Valide le dossier puis écrit un PDF vectoriel canonique. |
| `scene2d.analyze.pdf-to-multipage-vector` | `pdf` (`document`, `application/pdf`, `pdf-1.7-owow-multipage-vector-v1`) → `document` (`pdf_vector_document_spec`, `application/json`, `pdf-vector-document-v1`) | Restitue le document uniquement depuis un PDF exact du profil J30. |

Chaque `scene` suit le contrat `svg_primitive_spec` de J28 et chaque
`annotations` le contrat `pdf_text_annotations` de J29. Chaque page est
validée selon ces profils, et toutes doivent avoir les mêmes largeur et
hauteur; une dimension de page ne dépasse pas 14 400 points. L'ordre des
éléments est conservé dans chaque scène. La sérialisation construit un
page tree canonique dont les enfants suivent l'ordre de `pages`; le flux de
contenu de chaque page dessine d'abord les formes de la scène, puis ses labels
dans l'ordre des annotations. Le nombre de pages, leur ordre et leurs contenus
sont donc déterministes pour le même document JSON canonique.

Les plafonds J30 s'appliquent à l'ensemble du dossier : JSON ≤ 8 Mio, PDF ≤
8 Mio, 8 000 primitives, 100 000 paires de points polygon/polyline, 256 labels
et 65 536 octets CP1252 agrégés. Les limites par page J28/J29 s'appliquent
aussi : J28 borne chaque scène à 1 000 primitives et 10 000 paires de points;
J29 borne ses labels, leur encodage et leurs champs. Les nombres restent finis
et de valeur absolue ≤ 1 000 000, avec les contraintes de type, dimensions,
coordonnées, couleur et police des deux profils de page. Le texte reste limité
à une ligne par label, encodée en CP1252/WinAnsi avec Helvetica Type 1
standard.

Le lecteur inverse ne lit aucun PDF général. Il accepte uniquement le profil
J30 produit par ce plugin, vérifie le payload du document, valide à nouveau
l'IR, reconstruit tout le fichier PDF canonique et exige l'égalité octet par
octet avant de restituer le JSON canonique. Il rejette les fichiers modifiés,
les sorties d'autres outils et toute construction hors profil.

J30 ne fournit ni pagination automatique, tableaux, paragraphes à flux,
images, texte riche ou autre format. Il ne rend pas les pixels, ne promet pas
une conformité d'impression et ne revendique ni PDF/A ni PDF/UA. Les formats
et octets J28/J29 ne changent pas.

Les validations J30 de génération PDF, lecture inverse, ordre des pages et
interopérabilité restent **`DEFERRED_USER`**. Les références utilisées comme
comparaisons de concepts uniquement sont
[PDF Association — ISO 32000-1 et page tree](https://pdfa.org/resource/iso-32000-1),
[Adobe — PDF 1.7, objets pages et ordre des pages](https://opensource.adobe.com/dc-acrobat-sdk-docs/standards/pdfstandards/pdf/PDF32000_2008.pdf),
[ReportLab — `showPage` et dessins vectoriels](https://docs.reportlab.com/reportlab/userguide/ch2_graphics/)
et sa [licence BSD](https://docs.reportlab.com/developerfaqs/), et
[fpdf2 — texte, tableaux et Unicode](https://github.com/py-pdf/fpdf2/blob/master/docs/index.md)
et sa [licence LGPL-3](https://github.com/py-pdf/fpdf2/blob/master/LICENSE).
Aucun code, texte ou asset n'est repris, et aucune dépendance n'est ajoutée.

## Profil J31 : rapport multipage avec tables bornées

Le white paper OWOW, section 5.3, prévoit dans le Tech Pack une nomenclature
et des matériaux, un tableau des tailles ou paramètres de fabrication, et une
checklist de contrôle qualité. J31 ajoute deux opérations au plugin pour ces
contenus structurés, sans modifier les contrats ou octets J28–J30. Le format
PDF est `pdf-1.7-owow-report-v1`; l'IR est de kind `pdf_report_spec` et de
format `pdf-report-v1`.

| Opération | Entrée → sortie | Résultat |
| --- | --- | --- |
| `scene2d.synthesize.report-to-pdf` | `document` (`pdf_report_spec`, `application/json`, `pdf-report-v1`) → `pdf` (`document`, `application/pdf`, `pdf-1.7-owow-report-v1`) | Valide et dessine le rapport canonique multipage. |
| `scene2d.analyze.pdf-to-report` | `pdf` (`document`, `application/pdf`, `pdf-1.7-owow-report-v1`) → `document` (`pdf_report_spec`, `application/json`, `pdf-report-v1`) | Restitue l'IR uniquement depuis un PDF exact du profil J31. |

La racine JSON contient `pages`, une liste ordonnée de 2 à 32 pages. Chaque
page a exactement `scene`, `annotations` et `tables`. `scene` suit le format
`svg_primitive_spec` de J28 et `annotations` le format
`pdf_text_annotations` de J29. Une table est positionnée par `x` et `y`, son
coin supérieur gauche; `column_widths` et `row_heights` fixent les dimensions
en points; `cells` est une matrice rectangulaire de textes; `header_rows` vaut
0 ou 1; `font_size` donne la taille en points et `alignments` contient un
alignement (`left`, `center` ou `right`) par colonne. Les cellules ont une
seule ligne et les dimensions sont explicites, sans fusion ni mise en page
automatique.

Le flux dessine dans cet ordre la scène, les annotations et les tables de
chaque page. Une table est une grille vectorielle aux filets noirs et cases
blanches. Les cellules utilisent Courier Type 1 standard encodée WinAnsi;
si la première ligne est déclarée en-tête, elle utilise Courier-Bold. Chaque
cellule est encodée en CP1252. Courier a une largeur fixe de 0,6 em par octet
CP1252; la validation exige que `0,6 × font_size × octets_CP1252` ne dépasse
pas `column_width - 4`, le padding horizontal étant de 2 points de chaque
côté. Chaque ligne doit avoir une hauteur supérieure ou égale à
`font_size + 4` points. Pour `h = row_heights[i]` et `s = font_size`, la ligne
de base, mesurée depuis le haut de la ligne, est placée à
`(h - 0,786 × s)/2 + 0,629 × s`, soit `h/2 + 0,236 × s`; ces coefficients
viennent de l'ascendant Courier Type 1 (0,629 em) et de son descendant
(0,157 em). Les alignements déclarés s'appliquent dans leur colonne. Les
largeurs de colonnes et hauteurs de lignes doivent être positives; la table
doit tenir entièrement dans la page, avec sa position et ses dimensions
contrôlées avant le dessin.

Les plafonds s'appliquent à tout le rapport : JSON ≤ 8 Mio, PDF ≤ 8 Mio,
2–32 pages, 128 tables et 16 384 cellules au total. Chaque page contient au
plus 4 tables; une table a 1–128 lignes et 1–16 colonnes. Les chaînes de labels
J29 et de cellules comptent ensemble pour au plus 65 536 octets CP1252; une
taille de police vaut 4–24 points. Les dimensions et coordonnées doivent être
finies, de valeur absolue ≤ 1 000 000; chaque page reprend les dimensions
J28/J30, au plus 14 400 points par côté. Les plafonds globaux J30 demeurent
applicables aux scènes et labels : 8 000 formes, 100 000 paires de points et
256 labels; les limites par page J28/J29 s'appliquent également. Les clés,
types, matrices non rectangulaires, textes non encodables en CP1252,
caractères de contrôle/de formatage ou retours à la ligne hors profil sont
refusés; les substituts Unicode ne sont pas encodables dans ce profil.

Le lecteur inverse ne lit pas un PDF général : il vérifie le payload privé du
rapport, valide ses valeurs, reconstruit tout le fichier canonique et exige
l'égalité octet par octet. Il ne restitue pas de sémantique ou de contenu
étranger au rapport OWOW. Les lignes visibles du tableau sont des dessins et
glyphes de page; elles ne constituent pas une structure PDF balisée pour
l'accessibilité et le profil ne revendique pas PDF/UA. Les paragraphes,
retours à la ligne, tables scindées, pagination automatique, cellules fusionnées,
images, polices externes, texte Unicode général et PDFs arbitraires restent
hors profil.

Les validations J31 de génération, d'analyse inverse, de glyphes, de
débordement et d'interopérabilité restent **`DEFERRED_USER`**. Les sources
utilisées pour comparer les concepts de grilles, de cellules et de dimensions
sont [ReportLab — tables et styles](https://docs.reportlab.com/reportlab/userguide/ch7_tables/)
et sa [licence BSD](https://docs.reportlab.com/developerfaqs/), ainsi que
[fpdf2 — tables](https://github.com/py-pdf/fpdf2/blob/master/docs/Tables.md)
et sa [licence LGPL-3](https://github.com/py-pdf/fpdf2/blob/master/LICENSE).
Le format cible est décrit par [PDF Association — ISO 32000-1](https://pdfa.org/resource/iso-32000-1).
Ces sources servent de benchmark seulement : aucun code, texte ou asset n'est
repris et aucune dépendance n'est ajoutée.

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
