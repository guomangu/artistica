# Grille d’acceptation — Jalon 30 : dossier PDF vectoriel multipage borné

## Portée et statut

Cette grille couvre le profil multipage J30 ajouté au plugin PDF vectoriel.
La revue de ce jalon est statique : aucun test, build, import, lancement de
plugin/handler, génération ou analyse PDF, ni rendu n’a été exécuté. Les
validations comportementales et d’interopérabilité restent
**`DEFERRED_USER`** jusqu’à une demande après la fin du développement.

## Contrats à vérifier

| Élément | Contrat J30 | Statut |
| --- | --- | --- |
| Profil PDF | `pdf-1.7-owow-multipage-vector-v1`, distinct des profils J28 et J29. | `DEFERRED_USER` |
| Artefact JSON | Kind `pdf_vector_document_spec`, format `pdf-vector-document-v1`; la racine contient exactement `pages`. Chaque page contient exactement `scene` et `annotations`. | `DEFERRED_USER` |
| Scène et annotations | `scene` respecte l’IR J28 `svg_primitive_spec`; `annotations` respecte l’IR J29 `pdf_text_annotations`. Chaque page applique tous les plafonds et contraintes de ces profils. | `DEFERRED_USER` |
| Synthèse | `scene2d.synthesize.multipage-vector-to-pdf` reçoit `document` (`pdf_vector_document_spec`, `application/json`, `pdf-vector-document-v1`) et produit `pdf` (`document`, `application/pdf`, `pdf-1.7-owow-multipage-vector-v1`). | `DEFERRED_USER` |
| Analyse inverse | `scene2d.analyze.pdf-to-multipage-vector` reçoit `pdf` (`document`, `application/pdf`, `pdf-1.7-owow-multipage-vector-v1`) et restitue `document` (`pdf_vector_document_spec`, `application/json`, `pdf-vector-document-v1`). | `DEFERRED_USER` |
| Ordre et dimensions | Le dossier contient de 2 à 32 pages ordonnées. Toutes ont les mêmes largeur et hauteur, chacune au plus 14 400 points. | `DEFERRED_USER` |
| Contenu des pages | Le page tree canonique conserve l’ordre de `pages`. Chaque page possède un flux de contenu déterministe qui dessine d’abord les formes J28, puis les labels J29 dans leur ordre d’entrée. | `DEFERRED_USER` |
| Lecture inverse exacte | L’analyse accepte seulement le profil canonique émis par J30, valide l’IR incorporée, reconstruit tout le PDF, exige l’égalité octet pour octet et restitue le JSON canonique. Les PDF généraux, altérés ou d’un autre outil sont refusés. | `DEFERRED_USER` |
| Bornes cumulées | JSON du document ≤ 8 Mio; PDF ≤ 8 Mio; primitives ≤ 8 000; paires polygon/polyline ≤ 100 000; labels ≤ 256; texte CP1252 agrégé ≤ 65 536 octets. | `DEFERRED_USER` |
| Bornes par page | Les plafonds J28/J29 par scène et annotations s’appliquent en plus des sommes globales. Dimensions, nombres, coordonnées, couleurs et police suivent aussi leurs contraintes respectives; les nombres sont finis et de valeur absolue ≤ 1 000 000. | `DEFERRED_USER` |
| Compatibilité | IDs, formats, règles et octets produits par les profils J28 et J29 restent inchangés. J30 est un profil et deux opérations distincts. | `DEFERRED_USER` |
| Limites produit | Aucun lecteur PDF général, image, texte riche, paragraphe, tableau, pagination automatique ni format supplémentaire. Pas de garantie de rendu, d’impression, PDF/A ou PDF/UA. | `DEFERRED_USER` |
| Documentation et manifeste | Les IDs, ports, formats, caps, limites, refus et statut différé concordent entre manifeste, handler, guide, README et cette grille; aucune dépendance nouvelle n’est déclarée. | `DEFERRED_USER` |

## Revue statique effectuée

- Les contrats J30 et les exclusions sont documentés dans le guide PDF et
  résumés dans le README.
- Cette grille reprend les mêmes opérations, artefacts, profil, ordre des
  pages, plafonds cumulés et engagements de compatibilité.
- Les références de benchmark restent des comparaisons de concepts :
  [PDF Association — ISO 32000-1 et page tree](https://pdfa.org/resource/iso-32000-1),
  [Adobe — PDF 1.7](https://opensource.adobe.com/dc-acrobat-sdk-docs/standards/pdfstandards/pdf/PDF32000_2008.pdf),
  [ReportLab — dessins et `showPage`](https://docs.reportlab.com/reportlab/userguide/ch2_graphics/)
  sous licence BSD, et [fpdf2 — documentation](https://github.com/py-pdf/fpdf2/blob/master/docs/index.md)
  sous licence LGPL-3. Aucun code, texte ou asset n’est repris et aucune
  dépendance n’est ajoutée.
- Aucun test comportemental, rendu ou interopérabilité n’est déclaré réussi;
  ces validations demeurent **`DEFERRED_USER`**.
