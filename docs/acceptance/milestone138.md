# J138 — validation de toutes les annotations de mots

## Grille d’acceptation statique

| Critère | État statique | Preuve à inspecter après intégration |
| --- | --- | --- |
| Toute annotation dans chaque tableau `words` présent est validée, aussi bien avec `granularity=segment` qu’avec `granularity=word`. Le mode d’export ne réduit pas la validation du document source. | Revue statique requise | Validation commune des mots dans `examples/plugins/subtitle_reference/subtitle_reference/plugin.py`. |
| `start_ms` et `end_ms` des mots sont des entiers stricts (un booléen ne compte pas comme un entier), avec `0 <= start_ms < end_ms <= duration_ms`. | Revue statique requise | Parseur et contrôle temporel commun des mots. |
| Chaque mot reste dans les bornes de son segment parent. Les mots sont conservés dans l’ordre fourni; les intervalles sont triés et ne se chevauchent pas. Une donnée invalide est refusée, jamais triée, réparée ou normalisée silencieusement. | Revue statique requise | Comparaison des bornes du mot et du segment parent, contrôle d’ordre/non-chevauchement, et chemins de projection du handler. |
| Le nombre cumulé de mots annotés dans tous les tableaux `words` du transcript ne dépasse pas 4096, dans les deux modes. Cette limite s’applique même lorsque l’export `segment` ne produit pas de cues mot. | Revue statique requise | Accumulateur global du handler indépendant de `granularity`, et contrat du manifeste. |
| Les plafonds restent distincts : jusqu’à 4096 segments, jusqu’à 4096 mots dans un tableau local `words`, au plus 4096 mots cumulés, et au plus 4096 cues exportés. Les limites de 1 MiB JSON, 16 KiB UTF-8 par cue et 8 MiB WebVTT restent appliquées. | Revue statique requise | Schéma plugin-owned, handler et extensions de limites du manifeste. |
| Le JSON Schema Draft 2020-12 exprime les limites locales avec `maxItems` sur `segments` et chaque tableau `words`. Le mot-clé ne limite qu’un tableau donné; le total entre plusieurs tableaux `words` est contrôlé par l’opération. | Revue statique requise | `audio-transcript.schema.json`, description du schéma et manifeste. Voir la [référence JSON Schema sur les tableaux et `maxItems`](https://json-schema.org/understanding-json-schema/reference/array). |
| La projection segment/word émet les textes et horodatages fournis à la granularité demandée, sans compléter, retirer, trier ou réécrire les annotations source. Les champs non projetés restent dans le JSON source séparé. | Revue statique requise | Construction des cues dans le handler, contrat et guides. |
| Manifeste, schéma, guides et grille décrivent les mêmes règles pour les deux modes, le cumul de mots et les plafonds. Aucun schéma global, validateur central ou runtime n’est modifié. | Revue statique requise | Diff J138, `adapter.json`, schéma plugin-owned et documents de sous-titres. |

## Scénarios comportementaux réservés

| Cas à valider ultérieurement | Résultat attendu | État |
| --- | --- | --- |
| Un mot valide dans un segment, export en mode `segment` puis en mode `word` | Les deux modes acceptent les annotations; chaque mode ne projette que sa granularité et les temps/textes restent identiques aux données source. | `DEFERRED_USER` |
| Mot avec champ de temps booléen, valeur non entière, intervalle vide/inversé ou borne au-delà de `duration_ms` | Rejet dans les deux modes; aucun cue partiel publié. | `DEFERRED_USER` |
| Mot valide dans la durée mais avant/après son segment parent | Rejet dans les deux modes. | `DEFERRED_USER` |
| Mots inversés ou chevauchants dans un tableau | Rejet dans les deux modes sans tri ni réécriture. | `DEFERRED_USER` |
| Plusieurs tableaux totalisant exactement 4096 mots, puis 4097 mots | Le cumul de 4096 est admissible si les autres limites sont respectées; le cumul de 4097 est refusé dans les deux modes, y compris lorsque `granularity=segment`. | `DEFERRED_USER` |
| Tableau local `words` vide, sous sa limite `maxItems`, égal à 4096 puis supérieur à 4096 éléments | Le schéma laisse le tableau vide valide; il borne chaque tableau local à 4096; l’opération applique en plus la limite cumulative globale. Le mode `word` refuse tout segment sans mot. | `DEFERRED_USER` |
| Dépassement des plafonds propres aux segments, cues, octets d’entrée, texte par cue ou document WebVTT | Rejet selon le plafond correspondant; aucune sortie tronquée ni limite confondue avec le cumul des mots. | `DEFERRED_USER` |
| Réexporter un même transcript aux deux granularités | Sorties déterministes, source JSON inchangée et aucune annotation omise du contrôle de validité. | `DEFERRED_USER` |

## Limites de validation

- J138 se limite à une revue statique et documentaire. Aucun test automatisé exécutable n’est ajouté ou lancé pour ce jalon.
- Aucun build, import du projet, installation ou runtime n’est exécuté. Aucun média n’est lu; aucun outil audio/vidéo, FFmpeg/ffprobe, API/Vast.ai, SSH, modèle, téléchargement, accès réseau ou GPU n’est utilisé.
- La revue UI/BrowserOS ne s’applique pas à ce jalon.
- Les cas comportementaux, limites réelles à l’exécution et fidélité des exports restent **`DEFERRED_USER`**; la readiness comportementale est **NON ÉVALUÉE**.
