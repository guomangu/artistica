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
