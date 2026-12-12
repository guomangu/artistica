# Grille d’acceptation — Jalon 24

## Portée et statut

Le plugin facultatif `dxf_reference` relie un sous-ensemble ASCII DXF R12
(AC1009) à un IR JSON géométrique 2D et émet un DXF R12 canonique depuis cet
IR. Il ne fait ni CAO paramétrique, ni B-Rep, ni dessin coté, ni conversion
STEP/IGES, ni rendu. Il ne déduit aucune unité physique et ne prétend pas
qu’une forme est fabricable ou imprimable.

**Toutes les validations comportementales restent `DEFERRED_USER`.** Cette
grille est documentaire et ne contient aucun test exécutable. Aucun test,
build, install, import du package OWOW, CLI, runtime, handler, plugin,
conversion ou outil CAD n’est utilisé pendant le jalon. Seuls la revue
statique et `git diff --check` sont autorisés.

## Contrats, formats et cardinalités

| Opération | Entrée → sortie | Attendu statique | Validation comportementale |
| --- | --- | --- | --- |
| `scene2d.analyze.dxf-r12-to-geometry-ir` | Un artefact `scene.2d`, `text/plain`, format `dxf-r12` au port `dxf` → un artefact `scene.2d`, `application/json`, format `owow-dxf-2d-v1` au port `geometry` | Référence explicitement le contrat de synthèse comme partenaire; reste `reversible:false` avec pertes lexicales et documentaires déclarées. | `DEFERRED_USER` — découverte explicite du plugin, analyse DXF, données et refus hors profil. |
| `scene2d.synthesize.geometry-ir-to-dxf-r12` | Un artefact `scene.2d`, `application/json`, format `owow-dxf-2d-v1` au port `geometry` → un nouvel artefact `scene.2d`, `text/plain`, format `dxf-r12` au port `dxf` | Valide l’IR exacte et écrit uniquement les entités géométriques prises en charge dans le wrapper R12 canonique. | `DEFERRED_USER` — synthèse, limites, refus fail-closed et compatibilité. |

Chaque opération attend exactement un artefact sur son port d’entrée, émet
exactement un artefact et n’accepte aucun paramètre libre. Le plugin et son
handler sont facultatifs et ne doivent pas être chargés implicitement. Une
sortie est un nouvel artefact : l’entrée humaine demeure intacte.

Le format de l’IR est `owow-dxf-2d-v1`; son payload JSON porte exactement la
racine `{ "schema_version": "1.0.0", "entities": [...] }`. Les entités
sont ordonnées et ont les formes exactes suivantes :

| `type` | Champs géométriques | Contraintes |
| --- | --- | --- |
| `point` | `position: [x, y]` | Deux coordonnées finies. |
| `line` | `start: [x, y]`, `end: [x, y]` | Deux points ordonnés. |
| `circle` | `center: [x, y]`, `radius` | Rayon strictement positif. |
| `arc` | `center`, `radius`, `start_angle_deg`, `end_angle_deg` | Rayon positif; angles distincts dans `[0, 360)`. Le sens est antihoraire; `end_angle_deg < start_angle_deg` signifie le passage par zéro. |
| `polyline` | `vertices: [[x, y], ...]`, `closed: bool` | Ordre des sommets et fermeture conservés; au moins 2 sommets ouverts ou 3 fermés. |

Les objets JSON doivent contenir exactement les clés déclarées. Les clés
inconnues ou dupliquées, objets/champs manquants, valeurs booléennes à la
place de nombres, nombres non finis et données hors limites sont refusés.
Une liste `entities` vide est admise.

## Wrapper et lexique DXF

Le seul wrapper admis est, dans cet ordre : `SECTION`, `HEADER`, `$ACADVER`,
`AC1009`, `ENDSEC`, `SECTION`, `ENTITIES`, les entités, `ENDSEC`, `EOF`.
Les tokens de wrapper, après retrait des espaces/tabulations extérieurs, et
leur ordre sont exacts; aucune autre section,
table, block, commentaire ou donnée avant/après n’est représentable. Une
section `ENTITIES` vide est permise. La sortie utilise ce wrapper, des fins de
ligne LF et une ligne finale LF.

Le fichier est ASCII strict avec des paires code-groupe/valeur sur lignes
physiques. LF et CRLF sont acceptés; CR isolé, octets non ASCII, lignes ou
valeurs vides et caractères de contrôle hors tabulation sont refusés. Les
espaces et tabulations extérieurs sont retirés des lignes de code et de
valeur. Une valeur géométrique doit être un token décimal complet, sans texte
ni suffixe. Les codes sont de 1 à 4 chiffres décimaux représentant une valeur
de `0` à `1071`; toute paire non admise par le profil est refusée.

| Limite | DXF et IR | Validation comportementale |
| --- | --- | --- |
| Octets | Entrée et sortie au plus 8 MiB. | `DEFERRED_USER` — seuil, troncature et sortie bornée. |
| Lignes DXF | Le DXF a au plus 100 000 lignes physiques et 65 536 octets par ligne. L’IR JSON n’a pas de limite de lignes ou de longueur de ligne; elle est bornée en octets, entités et sommets. | `DEFERRED_USER` — seuils DXF, CR/LF et lignes mal formées. |
| Entités | De 0 à 10 000 entités; une POLYLINE compte comme une entité. | `DEFERRED_USER` — limite et état vide. |
| Sommets de polylignes | De 0 à 10 000 au total dans le document; une POLYLINE ouverte exige 2 sommets, une fermée 3. | `DEFERRED_USER` — limites, cardinalités et somme multi-polylignes. |
| Nombres | Les coordonnées X/Y/Z effectives et les rayons sont finis et leur valeur absolue ne dépasse pas 1 000 000; tout rayon est strictement positif. Les angles sont dans `[0, 360)`. Un sous-débordement décimal non nul vers zéro est refusé; les représentations explicites de zéro restent permises. | `DEFERRED_USER` — NaN/Inf, overflow, sous-débordement, zéro et bornes. |

Le parseur convertit les nombres décimaux en binary64. Les décimales de
l’entrée peuvent donc ne pas rester lexicalement identiques; le writer choisit
une représentation décimale courte qui retrouve la valeur binary64. Les
coordonnées Z absentes valent zéro; toute coordonnée Z fournie doit être zéro.
Le résultat n’associe ni unité, ni échelle physique aux valeurs.

## Entités et groupes admis

Seuls `POINT`, `LINE`, `CIRCLE`, `ARC` et `POLYLINE` 2D simple avec ses
`VERTEX` puis `SEQEND` sont pris en charge. L’ordre des entités et des sommets
est préservé; le flag de fermeture de POLYLINE est conservé. Les codes
géométriques propres à chaque entité sont les seuls champs admis en plus des
champs communs suivants, qui sont facultatifs s’ils ont leur valeur par
défaut : layer `0` (code 8), linetype `BYLAYER` (6), color `256` (62),
thickness `0` (39) et extrusion `(0,0,1)` (210/220/230). Les handles, styles,
attributs dupliqués, attributs inconnus et valeurs communes non par défaut
sont refusés.

| Entité/profil | Attendu statique | Validation comportementale |
| --- | --- | --- |
| `POINT` | Coordonnées X/Y requises; Z absent ou zéro. Aucun autre attribut non déclaré. | `DEFERRED_USER` — champs requis, doublons, Z et refus d’attributs. |
| `LINE` | Départ X/Y et arrivée X/Y requis; Z de chaque extrémité absent ou zéro. L’ordre départ→arrivée est conservé. | `DEFERRED_USER` — coordonnées, Z et ordre. |
| `CIRCLE` | Centre X/Y, rayon `0 < r ≤ 1 000 000`; Z absent ou zéro. | `DEFERRED_USER` — rayon, centre, Z et attributs non supportés. |
| `ARC` | Centre X/Y, rayon `0 < r ≤ 1 000 000`, angles distincts dans `[0,360)`; parcours antihoraire. Z absent ou zéro. | `DEFERRED_USER` — limites, sens/wrap, égalité d’angles, Z. |
| `POLYLINE` | Code 66 exactement `1`; code 70, s’il est présent, vaut `0` (ouverte; défaut) ou `1` (fermée). Les X/Y dummy et élévation Z, s’ils sont fournis, valent zéro. | `DEFERRED_USER` — flags et valeurs dummy/élévation. |
| `VERTEX` / `SEQEND` | X/Y requis pour chaque sommet. Z, flags 70, largeurs 40/41 et bulge 42 valent zéro s’ils sont présents. `SEQEND` est obligatoire après les sommets; attributs inconnus/doublés refusés. | `DEFERRED_USER` — frontières, ordre, fermeture, valeurs par défaut, bulges/largeurs. |

Toutes les autres entités ou constructions sont refusées : versions autres
que AC1009, sections additionnelles, données 3D, extrusion, épaisseur,
unités ou échelle, handles et propriétés non représentables, splines,
dimensions, textes, blocks, références et autres extensions. Le profil ne
prétend pas que les polylignes décrivent des régions fermées valides ni que
les formes produites sont des solides CAO.

## Aller-retour, pertes et revue

Le chemin DXF → IR conserve la géométrie représentée, l’ordre des entités et
des sommets, les angles et le flag `closed`. Il perd la présentation
lexicale du DXF : espaces, fins de ligne originales, orthographe des nombres
et autres détails de sérialisation. Toute donnée non représentable est
refusée plutôt que supprimée. IR → DXF réécrit un document R12 canonique; il
ne restaure pas l’original octet par octet. La source n’est jamais modifiée.

| Élément à recouper statiquement | Validation comportementale |
| --- | --- |
| Manifeste, package et handler concordent sur IDs, directions, ports, kind/MIME/format, cardinalités, paramètres et sortie nouvelle. | `DEFERRED_USER` |
| Parser ASCII borné, paires de groupe exactes, wrapper AC1009/ENTITIES seulement, lignes LF/CRLF, codes et limites. | `DEFERRED_USER` |
| Entités et attributs autorisés, défauts communs, dimensions planes, radii/angles, POLYLINE/VERTEX/SEQEND et fermeture. | `DEFERRED_USER` |
| Validateur IR exact, nombres finis/bornés, clés dupliquées/inconnues, ordre, entités vides et limites agrégées. | `DEFERRED_USER` |
| Sortie R12 entièrement canonique et bornée; aucune sortie partielle n’est publiée en cas d’erreur. L'en-tête ne fournit pas d'étendues ni de vue. | `DEFERRED_USER` |
| Pertes lexicales, absence d’unités/échelle et limites CAO/impression clairement expliquées. | `DEFERRED_USER` |
| Sources immuables, nouvel artefact, aucune dépendance, processus externe ou effet de bord. | `DEFERRED_USER` |

Aucune validation comportementale ou automatisée n’est marquée réussie. La
revue de cette grille et les contrôles Git statiques ne vérifient ni la
conversion réelle ni son raccordement au runtime. Les références Autodesk
DXF R12 et ezdxf R12 Writer (MIT) consignées dans `ROADMAP.md` sont
conceptuelles; aucun code, texte, asset ou dépendance n’est repris.
