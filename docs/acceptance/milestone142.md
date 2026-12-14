# J142 — corrections versionnées de listes de mots

## Grille d’acceptation statique

| Critère | État statique | Preuve à inspecter après intégration |
| --- | --- | --- |
| Le patch accepte les versions exactes `1.0.0` et `1.1.0`. La lecture de `1.0.0` reste stricte et conserve uniquement ses cibles scalaires historiques (`text`, `start_ms`, `end_ms`); `1.1.0` ajoute le remplacement facultatif de la liste complète `words` d’un segment. | Revue statique requise | Sélecteur de version et allowlist du handler; schéma et manifeste `examples/plugins/subtitle_reference/`. |
| En `1.1.0`, `/segments/{i}/words` cible un segment existant. `expected` vaut `null` exactement si le champ `words` est absent; sinon il doit égaler l’array source complet, avec égalité stricte des types et des valeurs. | Revue statique requise | Résolution de cible, précondition et comparaison JSON typée dans le handler; schéma `audio-transcript-correction.schema.json`. |
| Pour cette cible, `value` est soit `null` (retrait du champ facultatif), soit la liste complète des objets mot de remplacement. Une liste peut être vide si le contrat du transcript l’autorise. Aucun ajout, retrait ou changement d’un mot n’est implicite : ces opérations remplacent explicitement tout l’array, sans modifier texte ou temps d’autres champs. | Revue statique requise | Validation de `value`, remplacement de l’array sur copie et revalidation complète du transcript. |
| Chaque array `words` est plafonné localement à 4096 objets; le cumul de mots sur le transcript reste limité à 4096. Le cumul après toutes les corrections est vérifié lors de la validation complète, même si chaque liste prise séparément respecte son plafond. | Revue statique requise | `maxItems` dans le schéma et contrôles de caps dans le handler; le descriptif distingue la limite locale structurelle du cumul sémantique. |
| Le patch refuse une liste `corrections` vide et tout remplacement sans effet : `expected` identique à `value`, y compris un array inchangé ou l’absence représentée par `null`. Il refuse aussi les chemins identiques et tout chevauchement de chemin ancêtre/enfant au sein d’un patch, par exemple `/segments/0/words` avec `/segments/0/words/0/text`. | Revue statique requise | Contrôles de non-vacuité, no-op, unicité et recouvrement avant application dans le handler; `minItems` du schéma pour la liste vide. |
| Les règles antérieures restent actives : clés et structures fermées, types exacts (un booléen n’est pas un entier), chemins scalaires autorisés, index existants et canoniques, aucune cible ou clé inconnue. Le hash SHA-256 minuscule est calculé sur les octets exacts de la source; un hash obsolète ou un `expected` incompatible interdit la sortie. | Revue statique requise | Parseur et allowlist versionnée, contrôles du hash et des préconditions dans le handler; schéma versionné. |
| Le handler valide source et patch, applique toutes les opérations en mémoire sur une copie, puis revalide intégralement le transcript : bornes temporelles, ordre, non-chevauchement, contenu des mots dans les segments et plafond cumulatif. Il n’écrit ni sur la source ni sur le patch et ne publie la nouvelle sortie JSON qu’après succès complet, sans artefact partiel. | Revue statique requise | Ordre des contrôles, copie, validation finale et retour de sortie dans le handler; provenance décrite au manifeste et dans les guides. |
| Les caps précédents restent cumulatifs et explicites : source ≤1 MiB, patch ≤1 MiB, entrées combinées ≤2 MiB, sortie JSON ≤1 MiB, corrections ≤4096; chaque array de mots ≤4096 et mots cumulés ≤4096 après validation finale. Un dépassement n’émet pas de sortie tronquée ou partielle. | Revue statique requise | Limites d’entrée/sortie du handler et du manifeste; contrôle du cumul après application. |
| Le schéma fermé distingue les garanties structurelles (version reconnue, clés exactes, forme des valeurs, plafonds locaux) des règles sémantiques nécessitant la source (hash courant, présence du champ, comparaison `expected`, existence/résolution des segments, no-op, chevauchement, cumul et invariants temporels du transcript final). | Revue documentaire et statique requise | `audio-transcript-correction.schema.json` et documentation du plugin; aucun invariant inter-champs ne doit être présenté comme garanti par JSON Schema seul. |

## Migration et exemples illustratifs

Un patch historique conserve sa version `1.0.0` et sa cible scalaire. Le format
`1.1.0` est requis seulement pour remplacer la liste `words` d’un segment.
Le hash de zéros ci-dessous est un placeholder : chaque exemple réel doit
porter le SHA-256 des octets exacts de son transcript source. Les chemins
supposent que les segments existent.

Compatibilité v1.0, sans migration implicite :

```json
{
  "schema_version": "1.0.0",
  "source_sha256": "0000000000000000000000000000000000000000000000000000000000000000",
  "corrections": [
    {
      "path": "/segments/0/text",
      "expected": "ancienne parole",
      "value": "parole corrigée"
    }
  ]
}
```

En v1.1, l’absence initiale de `words` se représente par `expected: null`; la
valeur est la liste complète et ordonnée à installer :

```json
{
  "schema_version": "1.1.0",
  "source_sha256": "0000000000000000000000000000000000000000000000000000000000000000",
  "corrections": [
    {
      "path": "/segments/0/words",
      "expected": null,
      "value": [
        { "start_ms": 120, "end_ms": 380, "text": "ancienne" },
        { "start_ms": 390, "end_ms": 720, "text": "parole" }
      ]
    }
  ]
}
```

Pour retirer les mots, `expected` doit être l’array complet actuellement
présent et `value` doit être `null`. Pour réviser un array existant, `expected`
contient ce même array exact et `value` le nouvel array entier. Ces changements
ne modifient pas les autres champs du segment. Un remplacement d’array et une
correction de l’un de ses mots dans le même patch sont refusés comme chemins
ancêtre/enfant qui se chevauchent.

## Scénarios comportementaux réservés

| Cas à valider ultérieurement | Résultat attendu | État |
| --- | --- | --- |
| Patch v1.0.0 existant avec correction scalaire valide; puis version 1.1.0 avec correction scalaire valide | Les deux formats conservent leur sémantique stricte; v1.0 ne gagne pas la cible d’array. | `DEFERRED_USER` |
| v1.1 : `words` absent avec `expected: null`, array présent avec `expected` égal à l’array entier, puis array attendu différent ou de type différent | Seule la précondition exacte correspondant à l’état source est acceptée. | `DEFERRED_USER` |
| Remplacement par une liste valide, liste vide si permise, ou `null` pour retirer le champ facultatif | La liste complète est installée ou le champ supprimé seulement après revalidation complète. | `DEFERRED_USER` |
| `expected` et `value` sont identiques, array inchangé, champ absent représenté par `null` des deux côtés, ou `corrections` vide | Rejet comme patch sans effet ou vide, sans sortie. | `DEFERRED_USER` |
| Deux corrections identiques, ou remplacement de `/segments/i/words` combiné à un chemin `/segments/i/words/j/...` | Rejet des chemins dupliqués et de tout chevauchement ancêtre/enfant, sans ordre d’application ambigu. | `DEFERRED_USER` |
| Array de 4096 mots dans une correction, array de 4097, ou plusieurs arrays dont le cumul final vaut respectivement 4096 et 4097 | Les valeurs aux caps passent si les autres règles sont satisfaites; tout dépassement local ou cumulatif est refusé. | `DEFERRED_USER` |
| Mot avec champ inconnu, clés supplémentaires, booléen dans un timestamp, flottant, bornes invalides, ordre incorrect, chevauchement ou mot hors segment | Rejet par validation stricte et revalidation intégrale, sans coercition ni sortie. | `DEFERRED_USER` |
| Hash source exact, hash stale, mauvais hash, `expected` périmé, cible/index absent ou chemin non allowlisté | Seules les préconditions et cibles correspondant à la source exacte sont acceptées; tout autre cas échoue sans sortie. | `DEFERRED_USER` |
| Une correction d’array est valide seule, mais l’ensemble final dépasse le cumul ou invalide un autre invariant du transcript | La revalidation finale refuse toute l’opération; aucun résultat partiel n’est publié. | `DEFERRED_USER` |
| Source, patch, entrée combinée, sortie, nombre de corrections ou array local juste à la limite puis juste au-delà | Caps respectés aux bornes; dépassement refusé sans troncature ni artefact partiel. | `DEFERRED_USER` |

## Limites de validation

- J142 ajoute une grille d’acceptation documentaire uniquement. Aucun test exécutable n’est ajouté ou lancé.
- Aucun build, import du projet, installation ou runtime n’est exécuté. Aucun média/audio n’est ouvert ni traité; aucun outil FFmpeg/audio/vidéo, API/Vast.ai, SSH, réseau, modèle, téléchargement ou GPU n’est utilisé.
- La revue statique doit vérifier le schéma et le manifeste versionnés, la lecture v1.0, l’extension v1.1, les caps, l’allowlist, l’application sur copie et la revalidation finale.
- Les comportements réels, la compatibilité avec des éditeurs, les cas aux limites et la qualité des corrections restent **`DEFERRED_USER`**; la readiness est **NON ÉVALUÉE**.
