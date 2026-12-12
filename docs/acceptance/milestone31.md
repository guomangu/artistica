# Grille d’acceptation — Jalon 31 : tableaux techniques à grille fixe pour PDF

## Portée et statut

Cette grille décrit le profil de rapport J31 ajouté au plugin PDF vectoriel,
pour structurer les tableaux de nomenclature, de tailles ou paramètres de
fabrication, et de contrôle qualité du Tech Pack. La revue de ce jalon est
statique. Aucun test, build, import, lancement de plugin ou handler,
génération, analyse ou rendu PDF n’est lancé. Les validations comportementales
et d’interopérabilité restent **`DEFERRED_USER`** jusqu’à une demande après la
fin du développement.

## Contrats à vérifier

| Élément | Contrat J31 | Statut |
| --- | --- | --- |
| Profil PDF | `pdf-1.7-owow-report-v1`, distinct et additif par rapport aux profils J28, J29 et J30. | `DEFERRED_USER` |
| Artefact JSON | Kind `pdf_report_spec`, format `pdf-report-v1`; l’objet racine contient exactement `pages`. Le rapport a de 2 à 32 pages ordonnées. | `DEFERRED_USER` |
| Structure de page | Chaque page contient exactement `scene`, `annotations` et `tables`. `scene` suit l’IR J28 `svg_primitive_spec`; `annotations` suit l’IR J29 `pdf_text_annotations`; `tables` est une liste de tables J31. Les pages ont les mêmes dimensions. | `DEFERRED_USER` |
| Structure de table | Chaque table contient exactement `x`, `y`, `column_widths`, `row_heights`, `cells`, `header_rows`, `font_size` et `alignments`. `x`,`y` donnent le coin haut-gauche; `cells` est rectangulaire; les largeurs de colonnes et hauteurs de lignes correspondent aux dimensions des cellules. | `DEFERRED_USER` |
| Synthèse | `scene2d.synthesize.report-to-pdf` reçoit `document` (`pdf_report_spec`, `application/json`, `pdf-report-v1`) et produit `pdf` (`document`, `application/pdf`, `pdf-1.7-owow-report-v1`). | `DEFERRED_USER` |
| Analyse inverse | `scene2d.analyze.pdf-to-report` reçoit `pdf` (`document`, `application/pdf`, `pdf-1.7-owow-report-v1`) et restitue `document` (`pdf_report_spec`, `application/json`, `pdf-report-v1`). | `DEFERRED_USER` |
| Rendu de table | Les lignes et colonnes sont dessinées en grille vectorielle déterministe, fond blanc et filets noirs. Le texte est mono-ligne, encodé CP1252/WinAnsi; Courier et Courier-Bold Type 1 standard fournissent la largeur fixe. Les colonnes utilisent `left`, `center` ou `right` selon `alignments`. La première ligne est en gras quand `header_rows` vaut 1. | `DEFERRED_USER` |
| Mesure et placement | La largeur Courier est de 0,6 em par caractère CP1252. Avec 2 points de marge de chaque côté, le texte encodé doit tenir dans la largeur de cellule. La hauteur de ligne est au moins `font_size + 4` points. Depuis le haut, la baseline vaut `row_top + (row_height - 0.786 * font_size) / 2 + 0.629 * font_size`, équivalente à `row_top + row_height / 2 + 0.236 * font_size`. Chaque tableau tient dans les limites de page; la position et les dimensions sont finies et bornées. | `DEFERRED_USER` |
| Ordre de dessin | Chaque page dessine la scène J28, puis les labels J29, puis les tableaux dans leur ordre d’entrée; l’ordre des pages et des lignes/colonnes est conservé. Les ressources de polices PDF et les références page tree, contenus, xref et trailer pointent vers les objets corrects. | `DEFERRED_USER` |
| Lecture inverse exacte | Le lecteur accepte uniquement un PDF canonique de ce profil, valide le payload, reconstruit le document complet et exige l’égalité octet pour octet avant de restituer le JSON canonique. Les PDF altérés ou d’autres profils sont refusés. Les chaînes de cellules sont encodées sans injection d’opérateurs PDF; un débordement fait échouer entièrement l’opération. | `DEFERRED_USER` |
| Bornes de document | JSON et PDF ≤ 8 Mio; pages ≤ 32; tables ≤ 128; cellules ≤ 16 384; texte CP1252 cumulé des labels et cellules ≤ 65 536 octets. | `DEFERRED_USER` |
| Bornes de table | Au plus 4 tables par page; de 1 à 128 lignes, 1 à 16 colonnes et 16 384 cellules au plus pour tout le document; `header_rows` vaut 0 ou 1; police entre 4 et 24 points. | `DEFERRED_USER` |
| Bornes héritées | Les formes (≤ 8 000), paires de points polygon/polyline (≤ 100 000) et labels (≤ 256) suivent J30; les caps par page de J28/J29 s’appliquent également : ≤ 1 000 primitives, ≤ 10 000 paires de points et ≤ 256 labels. Les nombres sont finis et de valeur absolue ≤ 1 000 000; chaque dimension PDF est ≤ 14 400 points. | `DEFERRED_USER` |
| Compatibilité | Les profils et octets de sérialisation des sorties J28, J29 et J30 restent byte-for-byte inchangés. J31 dispose d’un marqueur de profil, d’opérations, d’un schéma et de ressources PDF propres. | `DEFERRED_USER` |
| Limites produit | Cellules simples sans fusion ni retour à la ligne; pas de wrapping, coupure de tableau, pagination automatique, image, texte Unicode général, police externe, PDF arbitraire ou structure PDF balisée. Le payload est réversible; le PDF ne revendique pas de sémantique de tableau accessible, de PDF/A ou de PDF/UA. | `DEFERRED_USER` |
| Cohérence du manifeste | Vérifier les IDs d’opération, les ports, kinds, formats, schéma, limites, profils et pertes entre manifeste, handler, guide, README et cette grille; aucune nouvelle dépendance n’est déclarée. | `DEFERRED_USER` |

## Revue statique et validations différées

- La revue statique doit confirmer l’accord entre le handler, le manifeste,
  les documents et cette grille pour les ports, schémas, types, quotas et
  limitations; vérifier les références aux ressources PDF et l’échappement
  des cellules CP1252.
- Elle doit également confirmer l’absence de suppression ou de modification
  des chemins de sérialisation des profils J28–J30.
- Cette grille ne constitue pas un résultat de test. L’écriture et l’analyse
  PDF, les métriques et glyphes Courier, les limites de page, le round-trip
  octet pour octet et l’interopérabilité sont encore **`DEFERRED_USER`**.
- La revue BrowserOS est sans objet : J31 n’ajoute aucune interface
  utilisateur.
- Les comparaisons de concepts restent [ReportLab Tables
  (BSD)](https://docs.reportlab.com/reportlab/userguide/ch7_tables/) et
  [fpdf2 Tables (LGPL-3)](https://github.com/py-pdf/fpdf2/blob/master/docs/Tables.md)
  avec leurs licences respectives. Aucun code, texte ou asset n’est repris et
  aucune dépendance n’est ajoutée.
