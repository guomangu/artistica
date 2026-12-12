# Pont DXF R12 ↔ géométrie 2D (Jalon 24)

Le plugin facultatif `examples/plugins/dxf_reference/` fournit deux opérations
distinctes sur un profil borné de DXF ASCII R12, dont la version de dessin est
AC1009. Il utilise uniquement la bibliothèque standard de Python : aucune
dépendance de CAO, aucun processus externe, réseau, GPU ou modèle n'est requis.
Le plugin n'est ni découvert ni chargé implicitement; son activation exige le
consentement explicite lié à son fingerprint, et chaque résultat est un nouvel
artefact.

## Contrats et formats

| Contrat | Entrée → sortie | Fonction |
| --- | --- | --- |
| `scene2d.analyze.dxf-r12-to-geometry-ir` | `dxf` (`scene.2d`, `text/plain`, `dxf-r12`) → `geometry` (`scene.2d`, `application/json`, `owow-dxf-2d-v1`) | Parse le profil DXF et crée une représentation géométrique structurée. |
| `scene2d.synthesize.geometry-ir-to-dxf-r12` | `geometry` (`scene.2d`, `application/json`, `owow-dxf-2d-v1`) → `dxf` (`scene.2d`, `text/plain`, `dxf-r12`) | Valide l'IR et écrit un DXF R12 canonique. |

Le contrat nomme le schéma logique
`owow.dxf-2d-geometry/1.0.0`; le format d'artefact reste
`owow-dxf-2d-v1`. Le payload JSON a exactement les clés `schema_version` et
`entities`; `schema_version` vaut exactement `1.0.0`. Ce champ de version du
payload est distinct de l'identifiant du schéma logique. La liste `entities`
peut être vide et garde l'ordre source :

```json
{
  "schema_version": "1.0.0",
  "entities": [
    { "type": "line", "start": [0, 0], "end": [20, 10] },
    { "type": "point", "position": [5, 6] },
    { "type": "circle", "center": [0, 0], "radius": 4 },
    { "type": "arc", "center": [0, 0], "radius": 8, "start_angle_deg": 0, "end_angle_deg": 90 },
    { "type": "polyline", "vertices": [[0, 0], [10, 0], [10, 10]], "closed": false }
  ]
}
```

Les formes permises et leurs clés sont exactement : `line` avec deux paires
`start`/`end`, `point` avec `position`, `circle` avec `center` et `radius`,
`arc` avec `center`, `radius`, `start_angle_deg` et `end_angle_deg`, et
`polyline` avec `vertices` et `closed`. Chaque vecteur est `[x,y]`;
`closed` est booléen. Les objets n'acceptent pas de clés supplémentaires.
Les champs inattendus, types non déclarés et nombres non finis échouent sans
conversion best-effort. L'IR décrit des primitives géométriques 2D; elle ne
contient ni contraintes paramétriques, ni unité physique, ni intention de
fabrication.

## Profil d'entrée et plafonds

Le DXF doit être ASCII avec fins de ligne LF ou CRLF et suivre exactement
cette séquence de paires code-groupe/valeur : `(0, SECTION)`, `(2, HEADER)`,
`(9, $ACADVER)`, `(1, AC1009)`, `(0, ENDSEC)`, `(0, SECTION)`,
`(2, ENTITIES)`, les records pris en charge, `(0, ENDSEC)`, `(0, EOF)`. Aucune
autre variable, section ou paire après EOF n'est acceptée; `TABLES`, `BLOCKS`
et toutes les autres sections sont refusées. Chaque ligne de code-groupe
contient de 1 à 4 chiffres ASCII représentant une valeur de 0 à 1071; les
espaces/tabs en début et fin de ligne sont retirés pour les lignes de code et
de valeur, mais les lignes ou valeurs vides et les espaces internes aux tokens
numériques sont refusés. Aucun handle (group code `5`) ni attribut inconnu
n'est accepté. Les seules entités sont `LINE`, `POINT`, `CIRCLE`, `ARC` et
`POLYLINE` 2D, cette dernière formée d'un `VERTEX` par sommet et terminée par
`SEQEND`. Il faut entre 0 et 10 000 entités et, pour l'ensemble des polylignes,
entre 0 et 10 000 sommets. Les entités et sommets gardent leur ordre.

Les données géométriques admises par entité sont les suivantes :

| Entité | Groupes de géométrie requis | Données optionnelles à leur valeur neutre |
| --- | --- | --- |
| `POINT` | `10` X, `20` Y | `30` Z = 0 |
| `LINE` | `10`/`20` début X/Y et `11`/`21` fin X/Y | `30`/`31` Z début/fin = 0 |
| `CIRCLE` | `10`/`20` centre X/Y, `40` rayon (0, 1 000 000] | `30` Z = 0 |
| `ARC` | `10`/`20` centre X/Y, `40` rayon (0, 1 000 000], `50` angle de départ, `51` angle de fin | `30` Z = 0 |
| `POLYLINE` | `66` = 1, `70` = 0 (ouverte) ou 1 (fermée), puis les enregistrements de sommets et `SEQEND` | Groupes factices `10`/`20` et élévation `30` facultatifs, égaux à 0 s'ils sont présents; chaque `VERTEX` exige `10`/`20`, avec `30`/`70`/`40`/`41`/`42` à 0 s'ils sont présents |

Pour `ARC`, les deux angles sont dans `[0,360)`, sont différents, et le sens
est antihoraire; si la fin est inférieure au départ, l'arc passe par zéro.
Une polyligne ouverte comporte au moins deux sommets et une polyligne fermée
au moins trois. Son en-tête utilise `66=1`, `70` vaut 0 (ouverte) ou 1
(fermée), les groupes factices `10`/`20` et l'élévation `30` peuvent être
omis; chacun vaut zéro s'il est présent. Chaque `VERTEX`
exige ses coordonnées `10`/`20`; les codes `30`, `70`,
`40`, `41` et `42` sont facultatifs, mais valent zéro s'ils sont présents.
Le group code `70` de la polyligne n'accepte que les valeurs
0 ou 1. Les propriétés communes facultatives ne sont admises qu'à leurs
valeurs neutres : layer `8` = `0`, linetype `6` = `BYLAYER`, color `62` =
`256`, thickness `39` = `0`, et extrusion `210`/`220`/`230` = `(0,0,1)`.
Toute autre valeur, bulge non nul, coordonnée Z non nulle, épaisseur ou
extrusion différente, attribut ou entité hors profil fait échouer l'analyse.
L'ordre des entités, sommets et état `closed` est conservé.

Le profil borne chaque artefact DXF et JSON à 8 Mio, le DXF à 100 000 lignes
physiques et 65 536 octets par ligne, le nombre d'entités à 10 000 et le
total de sommets des polylignes à 10 000. Les valeurs numériques géométriques
doivent être des tokens décimaux complets, finis, représentables en binary64
et de valeur absolue au plus 1 000 000. Les zéros explicites, y compris `-0`,
sont permis; un token non nul qui sous-déborde vers zéro est refusé. Le rayon
doit être strictement positif; les ordonnées Z admises sont zéro. Les angles
d'arc respectent la plage décrite ci-dessus. Ces limites réduisent le volume
de données traité, mais ne garantissent pas un plafond dur de temps CPU ou de
RSS.

Seuls les enregistrements, sections et propriétés listés ci-dessus sont
admis. Une version différente, une entité inconnue, une construction non
représentable ou une donnée incohérente est refusée plutôt que supprimée. Les
unités ne sont pas déterminées à partir du dessin et aucune conversion
d'échelle physique n'est effectuée.

Le writer utilise le même wrapper `HEADER`/`ENTITIES`/`EOF`, avec une fin de
ligne LF finale. Il parcourt les entités dans leur ordre d'entrée, sans les
regrouper par type, et écrit les paires de codes dans un ordre fixe pour
chaque entité; les sommets d'une polyligne suivent leur ordre dans l'IR.
Il n'émet pas d'étendues de dessin (`$EXTMIN`/`$EXTMAX`) ni de configuration
de vue; l'affichage initial dépend du logiciel CAO et peut demander un zoom
des étendues.

## Pertes et portée du trajet retour

Le trajet composé est `DXF R12 → IR JSON → DXF R12`. L'IR garde les entités
prises en charge, leurs coordonnées, l'ordre, les angles/rayons des arcs et la
fermeture des polylignes. Le sérialiseur reprend le même ordre d'entités dans
une représentation R12 canonique avec fins de ligne LF, et non une copie du
source : espaces, fins de ligne d'origine, lexèmes numériques et données non
portées par l'IR ne sont pas restitués. Les nombres de sortie utilisent la
représentation décimale la plus courte qui restitue leur valeur binary64; une
précision lexicale ou décimale arbitraire n'est pas conservée. Tout élément
source hors profil fait échouer l'analyse;
il n'est pas silencieusement perdu dans une conversion réussie.

Ce profil est un échange de primitives 2D, pas un système de CAO. Il ne fait
pas de B-Rep, ne gère ni cotations ni tolérances, n'émet pas STEP/IGES, et ne
garantit ni rendu particulier, ni validité mécanique, ni imprimabilité. Il ne
fournit aucun slicer ou outil de conception.

Les références utilisées pour concevoir les contrats sont la
[référence Autodesk DXF R12](https://damassets.autodesk.net/content/dam/autodesk/www/developer-network/platform-technologies/autocad-dxf-archive/acad_r12_dxf.pdf)
pour le format AC1009, ses groupes de codes et la structure des sections, ainsi que la
[documentation ezdxf R12 Writer](https://ezdxf.readthedocs.io/en/stable/addons/r12writer.html)
comme comparaison conceptuelle d'un profil d'écriture. La
[licence MIT d'ezdxf](https://github.com/mozman/ezdxf/blob/master/LICENSE)
a été vérifiée; aucune dépendance, aucun code, texte ou asset n'en est repris.

Cette intégration n'a pas été exécutée. Les validations de parsing, synthèse,
limites et interopérabilité restent **`DEFERRED_USER`**, jusqu'à l'achèvement
du framework et une demande ultérieure de l'utilisateur.
