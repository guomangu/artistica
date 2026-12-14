# J141 — patch strict de correction de transcript

## Grille d’acceptation statique

| Critère | État statique | Preuve à inspecter après intégration |
| --- | --- | --- |
| Le plugin déclare l’opération `text.correct.audio-transcript-patch` avec deux entrées JSON distinctes : le transcript source `owow-audio-transcript-v1` et un patch `owow-audio-transcript-correction-v1`. Elle produit une nouvelle sortie transcript; les deux entrées restent séparées et inchangées dans la provenance. | Revue statique requise | Contrat d’opération et handler dans `examples/plugins/subtitle_reference/adapter.json` et `subtitle_reference/plugin.py`. |
| Le format de patch est versionné et fermé : `schema_version` vaut exactement `1.0.0`, `source_sha256` est un SHA-256 hexadécimal minuscule de 64 caractères des octets exacts du transcript source, et `corrections` est une liste limitée à 4096 éléments. Chaque correction contient exactement `path`, `expected` et `value`. | Revue statique requise | `audio-transcript-correction.schema.json`; validation des clés et du hash dans le handler. |
| `path` est un JSON Pointer canonique allowlisté uniquement vers `text`, `start_ms` ou `end_ms` d’un segment existant (`/segments/i/...`) ou d’un mot existant (`/segments/i/words/j/...`). Les indices sont des entiers décimaux canoniques; chemins interdits, index inconnus, IDs inconnus ou chemins dupliqués sont refusés. Aucun ajout, retrait, déplacement ni remplacement d’objet complet n’est permis. | Revue statique requise | Motif du schéma; résolution de cible, allowlist et unicité des chemins dans le handler. |
| Les clés JSON dupliquées, clés supplémentaires, structures inconnues et constantes JSON non standard sont refusées. `expected` doit être exactement la valeur courante avec son type strict; `value` doit avoir le type strict du champ ciblé. Un booléen ne compte pas comme un entier. | Revue statique requise | Parseur fermé du patch et comparaison préconditionnelle typée dans le handler. |
| Le hash est comparé aux octets bruts de l’entrée source; toute empreinte obsolète ou invalide est refusée. Une valeur `expected` qui ne correspond pas au transcript exact est refusée avant publication. | Revue statique requise | Calcul/contrôle de `source_sha256` et vérification de chaque précondition `expected`. |
| L’opération lit et valide le transcript puis le patch, applique toutes les corrections en mémoire sur une copie et revalide l’intégralité du transcript résultant. Elle n’écrit jamais sur la source ou le patch; un nouvel artefact JSON n’est émis que si chaque étape réussit, sans artefact partiel. | Revue statique requise | Ordre des validations, copie en mémoire, revalidation complète et politique de sortie du handler/contrat. |
| Les limites sont appliquées séparément et cumulativement : source ≤1 MiB, patch ≤1 MiB, entrées combinées ≤2 MiB, sortie JSON ≤1 MiB, corrections ≤4096. Le format de sortie reste `owow-audio-transcript-v1`; les changements de texte ou de temps doivent respecter toutes ses règles de transcript. | Revue statique requise | Lecture bornée, caps du manifeste et sérialisation bornée du handler. |
| La correction n’appelle aucun moteur ASR ou modèle et n’infère ni ne complète de texte ou de minutage. Le transcript source et le patch sont conservés comme artefacts d’entrée/provenance; la sortie est un nouvel artefact corrigeable. | Revue documentaire requise | Handler sans dépendance de modèle, manifeste et guides. |
| Le format rappelle seulement, à titre conceptuel, les préconditions `test` et remplacements `replace` de RFC 6902; OWOW ne prétend pas produire un document RFC 6902 conforme. | Revue documentaire requise | BENCHMARKS et guide du pont de sous-titres; référence RFC 6902 déjà consultée par l’orchestrateur, sans nouvelle recherche. |

Exemple illustratif (le hash de zéros est un placeholder et doit être remplacé
par le SHA-256 réel des octets exacts du transcript source; les cibles
supposent que ces éléments existent) :

```json
{
  "schema_version": "1.0.0",
  "source_sha256": "0000000000000000000000000000000000000000000000000000000000000000",
  "corrections": [
    {
      "path": "/segments/0/text",
      "expected": "ancienne parole",
      "value": "parole corrigée"
    },
    {
      "path": "/segments/0/words/2/end_ms",
      "expected": 800,
      "value": 825
    }
  ]
}
```

## Scénarios comportementaux réservés

| Cas à valider ultérieurement | Résultat attendu | État |
| --- | --- | --- |
| Patch vide ou patch avec une correction textuelle et une correction de temps vers des cibles existantes | Le document respecte la structure fermée; la sortie, si les préconditions/hash et la revalidation passent, est un nouveau transcript UTF-8. | `DEFERRED_USER` |
| Hash de source exact, hash correspondant à d’autres octets, hash mal formé ou de casse/longueur invalide | Seul le hash exact des octets de l’entrée est accepté; les autres sont refusés sans sortie. | `DEFERRED_USER` |
| `expected` égal à la valeur source, puis différent ou d’un type différent | La première précondition correspond; les autres sont refusées, sans coercition. | `DEFERRED_USER` |
| `expected` ou `value` temporel booléen, flottant, chaîne ou entier hors des règles du transcript | Rejet avant publication; booléen jamais traité comme un entier. | `DEFERRED_USER` |
| Chemin vers un champ allowlisté existant, champ non allowlisté, mauvais segment/mot, index absent, index non canonique ou ID inconnu | Seules les cibles existantes et autorisées sont modifiables; toute autre cible est refusée. | `DEFERRED_USER` |
| Deux corrections vers le même chemin, clés dupliquées/inconnues ou champ supplémentaire dans le patch | Rejet fermé avant publication; aucune correction n’est appliquée silencieusement. | `DEFERRED_USER` |
| Correction valide isolément mais créant un intervalle invalide, un chevauchement, une mauvaise relation segment/mot ou autre transcript invalide | La revalidation complète refuse le document final et aucun artefact n’est publié. | `DEFERRED_USER` |
| Source ou patch à 1 MiB, entrées combinées à 2 MiB, plus d’une de ces limites, sortie à 1 MiB ou au-delà, corrections à 4096 ou 4097 | Les valeurs aux caps sont admises si toutes les autres règles tiennent; tout dépassement est refusé sans sortie tronquée. | `DEFERRED_USER` |
| Source et patch valides suivis d’une erreur tardive lors de la dernière correction | Aucune source n’est modifiée et aucun artefact de sortie partiel n’est publié. | `DEFERRED_USER` |

## Limites de validation

- J141 se limite à une revue statique et documentaire; aucun test automatisé exécutable n’est ajouté ou lancé.
- Aucun build, import du projet, installation ou runtime n’est exécuté. Aucun média/audio n’est ouvert ni traité; aucun outil FFmpeg/audio/vidéo, API/Vast.ai, SSH, réseau, modèle, téléchargement ou GPU n’est utilisé.
- Le schéma décrit la structure locale du patch. Le hash courant, la résolution des pointeurs, leur unicité, la correspondance `expected`, le type cible exact et la validité inter-champs du transcript final sont contrôlés par l’opération, pas garantis par JSON Schema seul.
- Les tests comportementaux, limites réelles et compatibilité restent **`DEFERRED_USER`**; la readiness est **NON ÉVALUÉE**.
