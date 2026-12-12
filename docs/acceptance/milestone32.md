# Grille d’acceptation — Jalon 32 : arcs elliptiques SVG `A/a`

## Portée et statut

J32 étend le profil `<path>` J27 du plugin facultatif
`examples/plugins/svg_primitive_reference/` dans l’opération existante
`scene2d.analyze.svg-to-primitives`. Le résultat reste un artefact
`svg_primitive_spec` destiné au port `scene` du synthétiseur natif
`svg.synthesize.primitives`; aucun nouvel ID, moteur, dépendance ou contrat
natif n’est introduit.

Cette grille est documentaire et couvre une revue statique seulement. Toutes
les validations de comportement, d’approximation et de composition restent
**`DEFERRED_USER`**. Aucun test exécutable n’est ajouté ou lancé. Aucun build,
install, import OWOW, CLI, runtime, handler, plugin, parsing d’exemple,
conversion ou rendu SVG n’est exécuté pendant ce jalon. Les seules commandes
de validation permises sont les opérations Git statiques et
`git diff --check`.

## Contrats et compatibilité

| Opération | Entrée → sortie | Attendu statique | Validation comportementale |
| --- | --- | --- | --- |
| `scene2d.analyze.svg-to-primitives` | Exactement un artefact `svg_document`, `image/svg+xml`, format `svg+xml`, port `document` → exactement un nouvel artefact `svg_primitive_spec`, `application/json`, format `json`, port `scene` | L’ID d’opération, le schéma `{width,height,elements}` et la sortie native restent inchangés. Le manifeste et le handler décrivent le même sous-profil `A/a`; la version de profil/contrat change pour invalider les résultats mis en cache affectés. | `DEFERRED_USER` |
| `svg.synthesize.primitives` (natif) | Exactement un `svg_primitive_spec`, `application/json`, format `json`, port `scene` → exactement un nouvel artefact SVG, `image/svg+xml`, format `svg+xml` | Le noyau natif n’est pas modifié; les points aplatis utilisent seulement les `polygon`/`polyline` admis. | `DEFERRED_USER` |

L’analyse ne prend aucun paramètre libre et laisse l’entrée humaine inchangée.
Le plugin reste optionnel et son activation/import requiert le consentement
explicite déjà prévu par le cycle des plugins. Une sortie n’est produite
qu’après validation complète du document et de tous ses tracés; toute erreur
refuse l’analyse entière au lieu de publier une sortie partielle.

## Syntaxe et sémantique des arcs

| Élément | Attendu statique | Validation comportementale |
| --- | --- | --- |
| Paramètres répétés | Chaque groupe `A/a` suit `rx ry rotation large-arc-flag sweep-flag x y`; plusieurs groupes sont consommés dans l’ordre sans nouvelle lettre de commande. Les commandes absolues et relatives restent distinguées. | `DEFERRED_USER` |
| Flags et séparateurs | Après `rotation`, un séparateur `comma-wsp` est requis avant `large-arc-flag`. Chaque flag est lexicalement un seul caractère ASCII `0` ou `1`; un séparateur est facultatif entre les flags et après `sweep-flag` avant la coordonnée `x`. Les flags contigus, par exemple `01`, et `x` contigu au second flag sont admis; les valeurs numériques alternatives (`+1`, `1.0`, `2`) sont refusées. Cette grammaire détaillée est identique dans handler, manifeste et guide; le README en résume les flags et limites sans contradiction. | `DEFERRED_USER` |
| Coordonnées | `A` résout `(x,y)` en absolu; `a` ajoute `(x,y)` au point courant. Les rayons, la rotation et les flags sont des paramètres non relatifs. | `DEFERRED_USER` |
| Choix de l’ellipse | La rotation oriente l’axe de l’ellipse; `large-arc-flag` sélectionne la portion courte ou longue et `sweep-flag` son sens angulaire. Le chemin continue exactement depuis le point courant jusqu’à l’extrémité déclarée. | `DEFERRED_USER` |
| Rayons et cas dégénérés | Les rayons négatifs sont pris en valeur absolue. Si l’ellipse initiale ne joint pas les extrémités, les deux rayons sont augmentés uniformément juste assez. Un rayon nul donne un segment droit; une extrémité finale identique au point courant omet l’arc. | `DEFERRED_USER` |
| Continuité | Les extrémités émises restent connectées au point précédent et au segment suivant; le point courant est mis à jour à l’extrémité SVG. Un arc réinitialise l’état de contrôles nécessaire aux règles de lissage Bézier. `Z/z` terminal ferme ensuite le contour sans dupliquer son point initial. | `DEFERRED_USER` |
| Cas invalide | Flags hors `0/1`, paramètres manquants, valeurs non finies, paramètres dérivés non représentables, coordonnées hors limites, ou subdivisions au-delà des caps refusent l’analyse entière. | `DEFERRED_USER` |

Plusieurs sous-chemins, `Z/z` non terminal, commandes inconnues, `fill-rule`,
transforms, styles CSS/hérités, unités, trous ou constructions qui exigent des
contours multiples restent refusés. Aucun chemin n’est réduit silencieusement
à son premier contour.

## Conversion en polyligne et plafonds

L’arc SVG endpoint-paramétré est converti en représentation centre/rayons/
angles selon les notes d’implémentation SVG2. La revue statique confirme que
les cas de correction des rayons, de rotation, de choix grand/petit arc et de
sens correspondent au contrat déclaré.

Après correction, soit `r = max(rx, ry)` et la tolérance J27 `ε = 0,25` unité
utilisateur. Pour `r > ε`, le pas maximal vaut
`min(π, 2 × acos(1 − ε/r))`; pour `r ≤ ε`, il vaut `π`. Le nombre de
segments est `ceil(abs(sweep) / pas_maximal)`. Chaque arc produit au plus 256
segments. La borne d’écart entre l’arc elliptique et chaque corde reste
`r × (1 − cos(pas_maximal/2)) ≤ ε`, démontrée par la transformation linéaire
de la borne de sagitta du cercle. Le calcul refuse toute valeur intermédiaire
non finie, tout point émis hors ±1 000 000, ou tout nombre de
segments/points qui dépasse les limites du profil. Les rayons corrigés, le
centre et les points générés doivent rester finis et chacun dans ±1 000 000,
conformément aux bornes du handler et du manifeste. Les extrémités sont
préservées afin d’éviter une discontinuité entre segments.

Les plafonds J27 sont partagés par le document entier :

| Ressource/plafond | Maximum statique |
| --- | ---: |
| Buffer source SVG et sérialisation JSON complète | 8 MiB chacun |
| Profondeur XML | 16 |
| Formes directes dans le document | 1 000 |
| Lettres de commande path explicites | 10 000 (inclut `M` initial et `Z/z`) |
| Instances de segments source | 10 000 (paquets répétés et closepath inclus; `M` initial seul exclu) |
| Segments de sortie des paths | 10 000 cumulés sur les paths du document |
| Paires de points JSON `polygon`/`polyline` agrégées | 10 000, formes J26 comprises |
| Segments par arc elliptique | 256 |
| Segments par Bézier | 256 |
| Profondeur de subdivision Bézier | 16 |
| Erreur géométrique maximale par corde | 0,25 unité utilisateur |
| Valeurs géométriques source et calculées | Finies et absolues ≤1 000 000 |

Le compteur de segments de sortie couvre les cordes `A/a`, les segments
linéaires et les cordes Bézier des paths, ainsi que la fermeture `Z/z`, selon
la règle uniforme précisée au manifeste. Les formes J26 restent couvertes par
le plafond partagé de paires de points. Les plafonds sont vérifiés par le
handler, mais ne sont pas un confinement dur de CPU/RSS ou un délai garanti.

## Compatibilité J27, pertes et refus

Les chemins J27 sans `A/a` doivent garder leurs points/sérialisations de sortie
byte-for-byte identiques; les primitives J26, les autres règles XML, formes,
styles, ordre documentaire et refus hors profil ne changent pas. La revue
statique vérifie qu’aucune suppression ni réécriture des branches J27
existantes n’introduit de régression de compatibilité.

L’IR conserve les paths sous forme de points et non la liste de commandes.
Les paramètres analytiques des arcs (rayons, rotation, flags et lexèmes) sont
perdus; les Béziers et arcs sont approximés. Les segments de ligne restent
exacts. Le synthétiseur natif ne peut pas restituer la commande A/a d’origine.
Aucun rendu identique, interprétation sémantique ou prise en charge universelle
de SVG n’est promis. Les éléments hors profil sont refusés, pas omis
silencieusement.

| Revue statique attendue | Validation comportementale |
| --- | --- |
| Scanner et tokenizer exigent `comma-wsp` avant flag1 après la rotation, lisent chaque flag strictement comme un caractère `0`/`1`, autorisent l’adjacence entre flags et après sweep avant `x`; ces règles, ainsi que les nombres et groupes répétés, correspondent au manifeste et au guide, tandis que le README en présente un résumé cohérent. | `DEFERRED_USER` |
| Conversion endpoint→centre suit SVG2, y compris valeurs absolues des rayons, correction par scaling, endpoint identique, rayon nul, rotation, grande/petite portion et sweep. | `DEFERRED_USER` |
| Le pas `min(π,2×acos(1−ε/r))` (ou π si `r≤ε`) implique `n=ceil(abs(sweep)/pas)≤256` et la borne de sagitta `r×(1−cos(pas/2))≤ε=0,25`; rayons corrigés, centre et points générés sont finis et dans ±1 000 000; budget global et refus des dépassements sont appliqués. | `DEFERRED_USER` |
| Continuité des points, fermeture par `Z/z`, reset des contrôles lisses et absence de sortie partielle sont cohérents avec les branches J27 existantes. | `DEFERRED_USER` |
| Les sorties des entrées sans A/a sont inchangées; aucune suppression des formes J26 ou des chemins J27 hors arcs; entrée humaine immuable, pertes expliquées, aucune nouvelle dépendance. | `DEFERRED_USER` |
| Le manifeste, l’acceptance, les docs et le README partagent ports, cardinalités, formats, caps, profils, pertes et limites. | `DEFERRED_USER` |

Les comparaisons de concepts sont le [standard SVG 2 — paths](https://www.w3.org/TR/SVG2/paths.html), ses [notes de conversion des arcs](https://www.w3.org/TR/SVG2/implnote.html), [svgpathtools (MIT)](https://github.com/mathandy/svgpathtools) et [svgpath2mpl (BSD-3-Clause)](https://github.com/nvictus/svgpath2mpl). Aucun code, texte, asset ou dépendance n’est repris.

Aucune validation comportementale ou visuelle n’est marquée réussie. La revue
statique et `git diff --check` ne prouvent ni le parsing, ni la tolérance
géométrique, ni la composition réelle du graphe.
