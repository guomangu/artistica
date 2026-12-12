# Grille d’acceptation — Jalon 29

## Portée et statut

J29 ajoute une paire d’opérations d’annotations textuelles au plugin facultatif
`examples/plugins/pdf_vector_reference/`. La scène `svg_primitive_spec` de J28
et les annotations restent deux artefacts distincts. Le nouveau profil possède
le format `pdf-1.7-owow-annotated-vector-v1`; les opérations et le profil
`pdf-1.7-owow-vector-v1` de J28 gardent leurs contrats et leurs octets.

Cette grille est documentaire et couvre une revue statique seulement. Aucun
test automatique, build, import OWOW, CLI, runtime, handler, plugin,
génération/lecture de PDF ou rendu n’est ajouté ou lancé. `git diff --check` et
les revues statiques sont les seules validations de ce jalon. Les vérifications
comportementales, visuelles et d’interopérabilité restent **`DEFERRED_USER`**.

## Contrats

| Opération | Entrée → sortie | Attendu statique | Validation comportementale |
| --- | --- | --- | --- |
| `scene2d.synthesize.annotated-primitives-to-pdf` | `scene` (`svg_primitive_spec`, `application/json`, `json`) + `annotations` (`pdf_text_annotations`, `application/json`, `pdf-text-annotations-v1`) → `pdf` (`document`, `application/pdf`, `pdf-1.7-owow-annotated-vector-v1`) | Valide séparément la géométrie J28 et les labels J29, puis produit une seule page PDF canonique, déterministe et bornée. | `DEFERRED_USER` |
| `scene2d.analyze.pdf-to-annotated-primitives` | `pdf` (`document`, `application/pdf`, `pdf-1.7-owow-annotated-vector-v1`) → `scene` (`svg_primitive_spec`, `application/json`, `json`) + `annotations` (`pdf_text_annotations`, `application/json`, `pdf-text-annotations-v1`) | N’accepte que le PDF canonique J29; valide le profil et son payload, reconstruit tout le fichier et exige l’égalité exacte des octets avant de restituer les deux artefacts. | `DEFERRED_USER` |

Ces opérations n’acceptent aucun paramètre libre. Chaque opération publie de
nouveaux artefacts et laisse ses sources humaines intactes. L’analyse J29 ne
modifie pas l’analyse ni la synthèse J28 et ne lit aucun PDF général.

## Schéma des annotations

L’artefact JSON d’annotations a exactement une clé racine `labels`, qui contient
au plus 256 éléments. Chaque label possède exactement les champs obligatoires
`x`, `y`, `text`, `font_size` et, facultativement, `color`.

| Champ | Contrat statique |
| --- | --- |
| `x` | Nombre fini, de valeur absolue ≤ 1 000 000; début horizontal du texte en unités utilisateur. |
| `y` | Nombre fini, de valeur absolue ≤ 1 000 000; ligne de base en unités utilisateur, comptée depuis le haut de page. |
| `text` | Chaîne non vide encodable strictement en CP1252/WinAnsi; les catégories Unicode `Cc`, `Cf` et `Cs` (dont CR et LF) sont refusées. |
| `font_size` | Nombre fini compris entre 1 et 72 points, bornes incluses. |
| `color` | Facultatif; `black`, `white`, `red`, `green`, `blue` ou `#RRGGBB`. Défaut `black`; `none` et les couleurs hors liste sont refusés. |

Les labels sont rendus avec Helvetica Type 1 standard et WinAnsiEncoding; la
police n’est pas embarquée. Le point `(x, y)` désigne le début, à gauche, de la
ligne de base. Le repère JSON part du coin supérieur gauche; le flux PDF convertit
`y` vers son repère inférieur gauche. Les labels sont horizontaux, alignés à
gauche, sans wrapping et dessinés après toutes les formes, dans l’ordre de
`labels`. La casse fournie pour une couleur hexadécimale reste dans le payload
canonique.

Les codepoints non représentables dans l’encodage CP1252, les textes vides et
les catégories Unicode `Cc` (contrôle), `Cf` (formatage) et `Cs` (substituts),
dont CR et LF, sont refusés avant publication. Aucun substituant, suppression
ou remplacement silencieux n’est appliqué.

## Page, plafonds et fidélité

La géométrie reprend la scène J28 inchangée: même page unique, dimensions et
projection Y, primitives, styles, budget de points et ordre des formes. Les
labels sont peints ensuite; le texte peut recouvrir une forme. Aucune unité
physique ou échelle d’impression n’est inférée.

| Ressource/plafond | Maximum statique |
| --- | ---: |
| Scène JSON | 8 MiB, plus les plafonds géométriques J28. |
| Annotations JSON | 8 MiB. |
| Labels | 256. |
| Texte CP1252 encodé | 65 536 octets agrégés. |
| Coordonnées `x` et `y` | Finies et ≤ 1 000 000 en valeur absolue. |
| Taille de police | 1–72 points. |
| Page | Une seule; dimensions positives ≤ 14 400 points par côté, comme J28. |
| PDF complet en entrée ou en sortie | 8 MiB. |

Le résultat utilise la police Type 1 Helvetica standard et les opérateurs de
texte PDF. L’aller-retour restitue exactement les deux IR du payload canonique;
il ne préserve pas les octets lexicaux des JSON sources. L’analyse inverse ne
reconstruit pas les labels depuis les opérateurs texte d’un PDF arbitraire: elle
exige le marqueur J29, les artefacts canoniques intégrés, la reconstruction du
PDF attendu et l’égalité complète des octets.

Le profil refuse notamment les PDF arbitraires ou modifiés, les pages multiples,
les polices embarquées ou externes, les glyphes hors CP1252, les catégories
Unicode `Cc`, `Cf` et `Cs`, les chaînes vides, le wrapping, la rotation,
les paragraphes, tables, styles de texte riches, scripts, actions, annotations,
images, gradients, transparence, ressources externes, données excédant les caps
et toute clé inconnue. Ce profil ne prétend pas produire du texte Unicode
arbitraire, des PDF/A, PDF/UA balisés ni des documents conformes à l’impression
ou à un procédé industriel.

## Revue statique et validations différées

| Revue statique attendue | Validation comportementale |
| --- | --- |
| Manifestes et handlers utilisent les mêmes deux IDs J29, versions, formats, types, ports, cardinalités et entrypoint; J28 reste inchangé. | `DEFERRED_USER` |
| Le schéma `pdf_text_annotations` est strict; seules `labels` et les clés prévues existent; les doublons JSON, valeurs non finies et clés inconnues sont refusés. | `DEFERRED_USER` |
| L’encodage CP1252, le plafond agrégé de 65 536 octets, les refus des catégories Unicode `Cc`/`Cf`/`Cs`, des caractères non encodables et les couleurs concordent entre handler, manifeste, guide et README. | `DEFERRED_USER` |
| Helvetica Type 1/WinAnsi, baseline `x`/`y`, inversion de l’axe Y, taille de police, alignement, ordre après les formes et limites de page sont cohérents. | `DEFERRED_USER` |
| Le PDF canonique J29 est borné à une page et 8 MiB; le lecteur inverse vérifie le marqueur et le payload, reconstruit le PDF complet et compare chaque octet avant de restituer les deux artefacts. | `DEFERRED_USER` |
| L’analyse PDF J28 et les formats J28 restent disponibles sans changement; aucun PDF arbitraire n’est accepté. | `DEFERRED_USER` |
| Aucun code ne lance subprocess/réseau/GPU, n’ajoute de dépendance ou n’écrit dans la source; l’opération reste déterministe et sans effet de bord. | `DEFERRED_USER` |
| README, guide, manifeste et cette grille ont les mêmes contrats, caps, couleurs, valeurs par défaut, pertes et refus. | `DEFERRED_USER` |
| Les références sont documentées comme benchmarks de concepts/licences; aucun code, texte ou asset n’est repris. | `DEFERRED_USER` |

Les références comparées sont [PDF Association — ISO 32000-1 (PDF 1.7)](https://pdfa.org/resource/iso-32000-1),
[ReportLab — API texte et graphiques](https://docs.reportlab.com/reportlab/userguide/ch2_graphics/) et sa
[licence BSD](https://docs.reportlab.com/developerfaqs/), [fpdf2 — fonctionnalités](https://github.com/py-pdf/fpdf2/blob/master/docs/index.md)
et sa [licence LGPL-3](https://github.com/py-pdf/fpdf2/blob/master/LICENSE), ainsi que la
[référence Adobe PDF 1.7](https://opensource.adobe.com/dc-acrobat-sdk-docs/standards/pdfstandards/pdf/PDF32000_2008.pdf).
Elles servent uniquement de comparaisons; aucune dépendance n’est ajoutée et
aucun code, texte ou asset n’est copié.

`git diff --check` et les revues statiques ne prouvent ni le rendu des glyphes,
ni la compatibilité des lecteurs PDF, ni la composition exécutable du graphe.
Ces validations restent **`DEFERRED_USER`** jusqu’à la fin du développement et
à une demande ultérieure de l’utilisateur.
