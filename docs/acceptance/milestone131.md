# J131 — culture du projet et références de benchmark

## Grille d’acceptance statique

| Critère | État statique | Preuve relue |
| --- | --- | --- |
| `CAHIER_DES_CHARGES.md` reste la source autoritaire; `CULTURE.md` en résume les priorités sans le remplacer ni lui ajouter de nouvelles exigences. | ☑ Revue statique | Comparaison du cahier et de `CULTURE.md`. |
| La culture distingue les aspirations du framework universel des capacités effectivement livrées, lesquelles restent conditionnées aux adaptateurs déclarés/activés et aux validations disponibles. Elle ne promet ni fonctionnement universel, ni gate/runtime qui n’existe pas. | ☑ Revue statique | `CAHIER_DES_CHARGES.md`, `CULTURE.md`, `README.md`. |
| Le README relie les repères de culture et de benchmark; ces liens ne changent pas les consignes d’exécution ni les capacités annoncées. | ☑ Revue statique | Liens ajoutés dans `README.md` et leurs cibles. |
| DVC est cité pour les concepts de DAG, de déclaration des sorties et de reprise/réutilisation; le document expose les limites d’application à OWOW. | ☑ Revue statique | Documentation primaire DVC et `BENCHMARKS.md`. |
| in-toto est décrit comme un modèle de Statement reliant sujet, digest et prédicat; OWOW ne signe pas ses données et n’est pas présenté comme conforme à une chaîne d’attestation in-toto. | ☑ Revue statique | Documentation primaire in-toto et `BENCHMARKS.md`. |
| SLSA est limité à son modèle de provenance logicielle/de build; le document précise la non-applicabilité directe aux transformations de médias OWOW. | ☑ Revue statique | Spécification primaire SLSA et `BENCHMARKS.md`. |
| Les sources sont datées et liées directement, avec liens de licence primaires : DVC et in-toto Apache-2.0; SLSA Community Specification License 1.0, sans généraliser cette licence à du code qui n’en relève pas. | ☑ Revue statique | `BENCHMARKS.md`; sources et licences relues le 14 décembre 2026. |
| Les benchmarks ne fournissent ni code ni dépendance repris dans OWOW. | ☑ Revue statique | `BENCHMARKS.md`, `pyproject.toml` inchangé dans le périmètre du jalon. |

## Validation

- Cette grille consigne une revue de texte et de références uniquement; elle ne valide aucune capacité, exécution ou comportement du framework.
- Aucun test automatisé, build, import/runtime OWOW, plugin, média, API/provider, accès Vast/SSH, GPU ou téléchargement de modèle n’est exécuté pour J131.
- Readiness globale : **NON ÉVALUÉE**; gate fermé; validation comportementale : **`DEFERRED_USER`**.
