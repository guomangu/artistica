# J164 — distinguer revue statique et maturité

## Portée

Le 2026-12-14, le glossaire de `framework-readiness.md` est clarifié après
J163. Un PASS de revue statique décrit uniquement les éléments examinés; il
peut enregistrer une preuve documentaire partielle sans déclarer une condition
de maturité satisfaite. `Non évalué` reste le statut des sept conditions tant
que les preuves requises ne permettent pas une conclusion complète. `DEFERRED_USER`
reste réservé aux validations comportementales ou d'installation non exécutées.

## Critères d’acceptation statiques

| Critère | Résultat requis | Vérification |
| --- | --- | --- |
| PASS statique | Une revue datée et référencée peut conclure PASS sur son périmètre documentaire; cela n’équivaut pas à la satisfaction d’une condition de maturité ni à l’ouverture du gate. | Comparer la définition au résumé et à la cellule J163. |
| Non évalué | Les sept conditions de maturité restent explicitement **Non évalué**; une preuve partielle est référencée séparément et ne remplace pas leur statut. | Vérifier le glossaire, le résumé et les sept lignes du tableau. |
| `DEFERRED_USER` | Les validations comportementales, l’installation, le build et les commandes OWOW non exécutés restent différés. | Vérifier la cellule J163 et la définition, sans installer, construire ni lancer OWOW. |
| J163 conservé | La cohérence documentaire des métadonnées d’installation garde son PASS statique daté du 2026-12-14, sans prétendre qu’un paquet a été construit, installé ou exécuté. | Comparer le résumé J163 et la condition « Consignes d’installation ». |
| Gate | Le gate global reste fermé; aucun PASS documentaire partiel ne déclare une condition de maturité satisfaite. | Vérifier la section « Gate objectif de transition ». |
| Portée historique | Les autres revues datées et faits historiques ne sont pas réécrits. | Revue du diff : seuls glossaire et nouveau document J164 sont concernés. |

## Limites

Cette clarification est documentaire seulement. Elle ne modifie aucun critère de
maturité et n’établit pas le comportement du framework. Aucun test, build,
import, installation, CLI, runtime, accès média, fournisseur, Vast.ai, SSH,
modèle, téléchargement ou GPU n’est exécuté; les validations différées restent
**`DEFERRED_USER`**.
