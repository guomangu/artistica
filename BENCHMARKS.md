# Registre des benchmarks conceptuels

Date de consultation et de revue documentaire : **2026-12-14**. Ce registre
compare des concepts utiles à OWOW; il ne prescrit ni compatibilité ni
comportement que le code n’implémente pas. Le cahier des charges reste
autoritaire.

## DVC — graphe d’étapes, sorties et reprise

### Concepts retenus

DVC décrit les pipelines comme des étapes reliées par leurs dépendances et
sorties. Ses commandes de pipeline permettent d’exécuter les étapes et de
récupérer des sorties mises en cache. Ces idées éclairent la représentation
explicite des étapes, de leurs entrées/sorties et des possibilités de reprise
dans OWOW.

### Limites et non-applicabilité

Cette comparaison ne propose pas d’adopter DVC, son cache, son format de
pipeline, ses commandes ou son modèle de stockage. OWOW conserve ses contrats,
son registre et ses règles de provenance propres. Une sortie présente dans une
archive OWOW n’est pas, de ce seul fait, une sortie DVC ou un résultat dont DVC
a vérifié la reproductibilité.

Sources primaires : [exécution des pipelines DVC](https://doc.dvc.org/user-guide/pipelines/running-pipelines), [structure de projet DVC](https://doc.dvc.org/user-guide/project-structure) et [licence DVC](https://github.com/treeverse/dvc/blob/main/LICENSE) (**Apache-2.0**).

## in-toto — sujet, empreinte et prédicat

### Concepts retenus

Le format de Statement in-toto lie un sujet, des digests et un prédicat
versionné. Cette séparation est un repère conceptuel pour structurer une
provenance qui relie des sorties et leurs empreintes aux détails d’une
transformation.

### Limites et non-applicabilité

OWOW ne produit pas de Statement in-toto, n’en revendique pas la conformité et
ne signe pas ses manifestes locaux. Le manifeste d’archive OWOW reste un
enregistrement local non signé et ne prouve ni l’identité de son auteur ni
l’authenticité des données. Il ne faut pas confondre une empreinte calculée
localement avec une attestation signée.

Sources primaires : [spécification in-toto Statement](https://github.com/in-toto/attestation/blob/main/spec/v1/statement.md) et [licence du projet in-toto attestation](https://github.com/in-toto/attestation/blob/main/LICENSE) (**Apache-2.0**).

## SLSA — provenance de builds logiciels

### Concepts retenus

La spécification SLSA Build Provenance fournit un modèle de provenance pour la
construction de logiciels, notamment les entrées, l’exécution et les sorties
d’un build. Elle sert de référence conceptuelle pour distinguer ces aspects
lorsqu’on décrit la provenance.

### Limites et non-applicabilité

SLSA Build Provenance concerne les builds logiciels. Elle ne constitue pas un
format de manifeste média OWOW et n’est pas une certification de la provenance
des médias traités par le framework. OWOW ne déclare aucune conformité SLSA et
ne reprend ni outil, ni schéma, ni code SLSA.

Sources primaires : [spécification SLSA Build Provenance v1.2](https://slsa.dev/spec/v1.2/build-provenance), [licence du contenu de spécification](https://github.com/slsa-framework/slsa/blob/main/LICENSE.md) et [README du projet SLSA](https://github.com/slsa-framework/slsa/blob/main/README.md). La **Community Specification License 1.0** couvre le contenu de spécification qu’elle gouverne, et non le code source; le README précise que certaines parties préexistantes restent sous Apache-2.0.

## Réutilisation

Ces benchmarks ont été examinés pour comparer des idées uniquement. **Aucun
code source, fichier de spécification, schéma ou dépendance de DVC, in-toto ou
SLSA n’a été repris dans OWOW.** Les liens et licences ci-dessus servent à
identifier les sources consultées; ils ne changent pas la licence du projet
OWOW ni ses exigences.
