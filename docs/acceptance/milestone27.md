# Grille d’acceptation — Jalon 27

## Portée et statut

J27 étend le plugin facultatif `examples/plugins/svg_primitive_reference/`
pour analyser un sous-ensemble SVG `<path>` dans l’opération existante
`scene2d.analyze.svg-to-primitives`. Le résultat reste un artefact
`svg_primitive_spec` destiné au port `scene` du synthétiseur natif
`svg.synthesize.primitives`; aucun nouvel ID, moteur, dépendance ou contrat
natif n’est introduit.

Cette grille est documentaire et couvre une revue statique seulement. Toutes
les validations de comportement, d’approximation et de composition restent
**`DEFERRED_USER`**. Aucun test exécutable n’est ajouté ou lancé. Aucun build,
install, import OWOW, CLI, runtime, handler, plugin, parsing d’exemple,
conversion ou rendu SVG n’est exécuté pendant ce jalon. Les seules commandes
de validation permises sont les opérations Git statiques et `git diff --check`.

## Contrats et compatibilité

| Opération | Entrée → sortie | Attendu statique | Validation comportementale |
| --- | --- | --- | --- |
| `scene2d.analyze.svg-to-primitives` | Exactement un artefact `svg_document`, `image/svg+xml`, format `svg+xml`, port `document` → exactement un nouvel artefact `svg_primitive_spec`, `application/json`, format `json`, port `scene` | L’ID d’opération reste inchangé; la version du plugin et du contrat est incrémentée pour invalider les résultats mis en cache selon le nouveau profil. Le JSON émis est `{width,height,elements}` et chaque forme source conserve sa position dans l’ordre documentaire. | `DEFERRED_USER` |
| `svg.synthesize.primitives` (natif) | Exactement un `svg_primitive_spec`, `application/json`, format `json`, port `scene` → exactement un nouvel artefact SVG, `image/svg+xml`, format `svg+xml` | Le JSON converti utilise uniquement `rect`, `circle`, `ellipse`, `line`, `polygon` ou `polyline` et les attributs natifs admis. Le noyau natif n’est pas modifié et le plugin ne duplique pas son implémentation. | `DEFERRED_USER` |

L’analyse ne prend aucun paramètre libre et laisse l’entrée humaine inchangée.
Le plugin reste optionnel et son activation/import requiert le consentement
explicite déjà prévu par le cycle des plugins. Une sortie n’est produite
qu’après validation complète du document et de tous ses tracés; toute erreur
refuse l’analyse entière au lieu de publier une sortie partielle.

## Profil XML et formes existantes

Les règles XML de J26 restent applicables: entrée ≤8 MiB en UTF-8 strict,
sans BOM ni UTF-16; déclaration XML initiale facultative, avec `encoding`
omis ou égal à UTF-8; PI/CDATA/DOCTYPE/ENTITY et références externes refusés;
commentaires bien formés admis puis perdus. La racine `svg` exige `width` et
`height` numériques, positifs et sans unité; `viewBox` est absent ou égal
numériquement à `0 0 width height`. Elle est sans namespace ou dans le
namespace SVG exact; ses enfants emploient le même namespace. Les namespaces
étrangers/mélangés, attributs namespacés, nesting, texte significatif, styles
CSS/hérités et constructions inconnues restent refusés. La profondeur XML
est limitée à 16.

Les primitives J26, leurs règles de géométrie/style et leur ordre ne changent
pas. J27 ajoute seulement un enfant direct `<path>` portant un `d` non vide
et les attributs de présentation directs déjà autorisés: `fill`, `stroke`,
`stroke-width`, `opacity`. Les autres attributs géométriques du path,
`fill-rule`, transform, unités, CSS, arcs elliptiques, multi-contours et trous
sont refusés plutôt que supprimés.

## Grammaire du tracé

| Commande | Paramètres par segment | Résultat dans l’IR |
| --- | --- | --- |
| `M/m` | Une paire initiale `x y`; une seule commande au début du path | Départ; les paires supplémentaires sans nouvelle lettre deviennent des `L/l` implicites |
| `L/l` | Une paire `x y` | Segment droit exact |
| `H/h` | Un `x` | Segment horizontal exact |
| `V/v` | Un `y` | Segment vertical exact |
| `C/c` | `x1 y1 x2 y2 x y` | Bézier cubique subdivisée |
| `S/s` | `x2 y2 x y` | Bézier cubique lisse; contrôle initial réfléchi après un contrôle cubique compatible, sinon égal au point courant |
| `Q/q` | `x1 y1 x y` | Bézier quadratique subdivisée |
| `T/t` | Une paire `x y` | Bézier quadratique lisse; contrôle réfléchi après un contrôle quadratique compatible, sinon égal au point courant |
| `Z/z` | Aucun paramètre; terminal | Ferme le contour destiné au `polygon`; un endpoint terminal identique au départ est retiré |

Un seul sous-path est accepté. Tout `M/m` explicite supplémentaire, `A/a`,
commande inconnue, chemin composé, `Z/z` non terminal, paquet incomplet,
token invalide ou caractère non consommé provoque un refus complet. SVG2
traite les paquets répétés selon la commande courante: notamment, les paires
supplémentaires d’un premier `M/m` deviennent des `L/l`; `S/s` et `T/t`
reflètent le contrôle précédent uniquement si la commande précédente est
compatible. Un dessin après `Z/z` ouvrirait un autre sous-path SVG et n’est
donc pas accepté dans ce profil.

Le lexer suit le sous-ensemble lexical numérique SVG2: décimaux et exposants
finis; espaces XML et `comma-wsp` permis; séparateur omis lorsque le token
suivant commence par `+`, `-` ou `.`, par exemple `M0 0L10-10` et
`M0 0L0.6.5 2 3`. Un point décimal terminal tel que `10.` est refusé. Les
tokens tronqués, signes sans chiffre, séparateurs mal formés, données
restantes, `NaN`, infinis, unités et dépassements sont refusés.

Les minuscules utilisent des coordonnées relatives au point courant; les
majuscules sont absolues. La première paire d’un `m` initial établit le point
de départ, puis ses paires implicites sont relatives conformément à SVG2.
Les points, contrôles réfléchis, valeurs résolues après relativisation et
coordonnées produites doivent rester finis et dans ±1 000 000. Les répétitions
de paramètres n’ordonnent jamais de trier ou réordonner les segments.

## Aplatissement, sorties et plafonds

Les commandes linéaires restent exactes. Les courbes cubiques/quadratiques
sont aplaties par subdivision Bézier déterministe. Chaque chord accepté doit
respecter une erreur géométrique maximale de **0,25 unité utilisateur du
viewBox**, démontrée par une borne conservatrice des contrôles au segment fini.
La profondeur de subdivision est ≤16 et chaque courbe produit ≤256 segments.
Si la tolérance ne peut pas être démontrée dans ces limites, toute l’analyse
échoue sans artefact de sortie.

Un path ouvert devient une `polyline` avec au moins deux paires de points; un
path fermé par `Z/z` devient un `polygon` avec au moins trois paires après
retrait d’un endpoint terminal égal au point initial. Le contour est fermé par
la sémantique du `polygon`, sans dupliquer l’endpoint de fermeture. Les
points de tous les éléments `polygon` et `polyline`, y compris ceux de J26,
partagent le plafond agrégé.

| Ressource/plafond | Maximum statique |
| --- | ---: |
| Buffer source SVG et sérialisation JSON complète | 8 MiB chacun |
| Profondeur XML | 16 |
| Formes directes dans le document | 1 000 |
| Lettres de commande path explicites | 10 000 (inclut le `M` initial et `Z/z`) |
| Instances de segments source | 10 000 (groupes répétés et closepath inclus; le `M` initial seul exclu; paires `M/m` suivantes traitées comme segments `L/l`) |
| Segments de sortie des paths | 10 000 cumulés sur les paths du document (lignes `L/l`, `H/h`, `V/v`, chords Bézier et fermeture `Z/z`) |
| Paires de points JSON `polygon`/`polyline` agrégées | 10 000, formes J26 comprises |
| Segments par courbe Bézier | 256 |
| Profondeur de subdivision Bézier | 16 |
| Erreur géométrique maximale par chord | 0,25 unité utilisateur |
| Valeurs géométriques sources et calculées | Finies, absolues ≤1 000 000 |

Le plafond de segments de sortie couvre les tracés `<path>`; les formes J26
`line`, `polygon` et `polyline` restent couvertes par le plafond partagé de
paires de points, pas par ce compteur de segments J27. Les plafonds sont
vérifiés par le handler, mais ne sont pas un confinement dur de CPU/RSS ou un
délai garanti. Les estimations de coût/mémoire ne sont pas des mesures
comportementales.

## Pertes et refus

L’IR conserve les primitives dans leur ordre documentaire, les styles directs
admis et la géométrie des paths sous forme de points. Les espaces, graphies
numériques, attributs/commandes source, commentaires, préfixes XML et ordre
lexical des attributs sont perdus. Les segments de ligne restent exacts; les
Béziers sont approximées et leur forme mathématique, leurs contrôles et leur
syntaxe ne peuvent pas être restitués par le synthétiseur natif. Aucun rendu
identique, interprétation sémantique ou prise en charge universelle de SVG
n’est promis. Les éléments hors profil sont refusés, pas omis silencieusement.

Le profil suit la syntaxe des paths de
[SVG 2 du W3C](https://www.w3.org/TR/SVG2/paths.html). `svgpathtools` est
uniquement une référence conceptuelle sous licence MIT; aucun code, texte,
asset ou dépendance n’est repris.

| Revue statique attendue | Validation comportementale |
| --- | --- |
| Manifeste, code et guides gardent l’ID/opération, ports, cardinalités et JSON du synthétiseur natif alignés; version du plugin/contrat change pour le nouveau comportement. | `DEFERRED_USER` |
| L’opération déterministe déclare un cache sûr pour les mêmes versions/fingerprints de contrat et de plugin; la version incrémentée invalide les anciennes clés. | `DEFERRED_USER` |
| Scanner, répétitions implicites, S/T, closepath terminal et refus de données invalides correspondent au sous-profil documenté. | `DEFERRED_USER` |
| Les bornes relatives/calculées, flatness au segment fini, subdivisions, compteurs globaux et échec sans sortie partielle sont présents dans le code. | `DEFERRED_USER` |
| Styles directs conservés; formes et commandes hors profil refusées; source non modifiée et pertes indiquées. | `DEFERRED_USER` |
| README, guides, manifeste et cette grille ont les mêmes limites; aucune dépendance/import croisé de plugin n’est introduit. | `DEFERRED_USER` |

Aucune validation comportementale ou visuelle n’est marquée réussie. La revue
statique et `git diff --check` ne prouvent ni le parsing, ni la tolérance
géométrique, ni la composition réelle du graphe.
