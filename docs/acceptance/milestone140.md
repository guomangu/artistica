# J140 — gain linéaire borné pour WAV PCM16

## Grille d’acceptation statique

| Critère | État statique | Preuve à inspecter après intégration |
| --- | --- | --- |
| Le plugin déclare l’opération locale `audio.process.pcm16-wav-linear-gain`, avec un unique WAV PCM16 J12 en entrée et un nouveau WAV canonique en sortie. Le WAV source reste un artefact distinct et inchangé. | Revue statique requise | Opération du manifeste et handler dans `examples/plugins/pcm_wav_reference/pcm_wav_reference/plugin.py`. |
| L’opération exige exactement le paramètre `gain_ppm` : entier strict, sans booléen ni conversion implicite, entre 0 et 4 000 000 inclus. Paramètre absent, clé supplémentaire et valeurs hors plage sont refusés; aucune valeur par défaut n’est appliquée. | Revue statique requise | Validation fermée des paramètres dans le handler; contrat, paramètres requis et bornes dans `adapter.json`. |
| `gain_ppm = 1 000 000` représente un facteur unitaire. Pour chaque échantillon signé `s`, le calcul correspond exactement à l’arrondi de `s × gain_ppm / 1 000 000` à l’entier le plus proche, avec les égalités éloignées de zéro pour les résultats positifs et négatifs. Le calcul est entier et ne dépend pas d’une arithmétique flottante. | Revue statique requise | Helper d’arrondi et boucle d’application du gain dans le handler; description du manifeste. |
| Toute la sortie PCM16 candidate est prévalidée avant la création/émission de l’artefact WAV. Si au moins un résultat est inférieur à −32768 ou supérieur à 32767, l’opération entière échoue; aucun clipping, saturation, WAV partiel ou artefact partiel n’est permis. | Revue statique requise | Passe de prévalidation des échantillons, création du tampon WAV après validation complète et retour atomique du handler. |
| Les paramètres de format et les ressources restent dans le profil existant : entrée WAV ≤8 MiB, PCM ≤5 760 000 octets, durée ≤30 s, fréquence 8 000–48 000 Hz, mono ou stéréo. La transformation ne change ni le nombre d’échantillons ni le nombre d’octets PCM; le nouveau WAV reste dans le plafond déclaré et est écrit avec le writer canonique existant. | Revue statique requise | Constantes/parser du handler, sérialisation WAV canonique et limites du manifeste. |
| Une modification de gain peut introduire une perte de quantification irréversible. L’opération ne se présente pas comme une normalisation, un limiteur, un égaliseur/EQ ou un mastering. Elle ne modifie aucun WAV en place et n’ajoute ni dépendance ni sous-processus. | Revue documentaire requise | `wav-pcm.md`, `adapters.md`, README et manifeste. |
| Le repère conceptuel FFmpeg `volume` indique un changement par facteur et la possibilité d’écrêtage; OWOW n’en reprend ni code ni dépendance et le handler refuse tout dépassement PCM16 sans clipping. | Revue documentaire requise | Section J140 de `BENCHMARKS.md` et lien déjà consulté vers la documentation FFmpeg `volume`. |

## Scénarios comportementaux réservés

| Cas à valider ultérieurement | Résultat attendu | État |
| --- | --- | --- |
| Gain unitaire sur les deux signes et les bornes −32768/32767 | Les échantillons et le PCM restent identiques; le WAV retourné est un nouvel artefact canonique et la source demeure inchangée. | `DEFERRED_USER` |
| `gain_ppm` égal à 0, 1 000 000, 4 000 000, juste hors plage, booléen, flottant, absent ou accompagné d’une autre clé | Les valeurs entières dans la plage sont acceptées sous réserve du signal; toute forme invalide est refusée sans valeur implicite. | `DEFERRED_USER` |
| Produits positifs et négatifs exactement à mi-entier, par exemple `1 × 500 000` et `−1 × 500 000` | L’arrondi entier donne respectivement 1 et −1 (égalités éloignées de zéro). | `DEFERRED_USER` |
| Échantillon positif ou négatif dont le gain arrondi dépasse la plage PCM16, incluant la frontière −32768/32767 | Rejet de l’opération complète; aucun écrêtage, saturation, sortie tronquée ou WAV partiel. | `DEFERRED_USER` |
| Un dépassement apparaît tard dans le WAV après des échantillons qui resteraient valides | La prévalidation couvre tout le signal avant la création de la sortie; aucun artefact n’est publié. | `DEFERRED_USER` |
| WAV PCM16 mono et stéréo aux limites valides de fréquence, durée et octets | Traitement dans les limites déclarées; ordre des canaux et nombre d’échantillons inchangés. | `DEFERRED_USER` |
| Entrée WAV, données PCM ou durée au-delà des plafonds du profil existant | Refus selon la limite correspondante; source inchangée et aucune sortie partielle. | `DEFERRED_USER` |
| Répétition du même gain sur la même source; puis tentative d’inverser un gain non unitaire | Sortie déterministe; la quantification rend généralement l’inverse non exact, sans promesse de reconstruction du signal initial. | `DEFERRED_USER` |

## Limites de validation

- J140 est limité à une revue statique du handler, du manifeste, des guides et de la grille; aucun test automatisé exécutable n’est ajouté ou lancé.
- Aucun build, import du projet, installation ou runtime n’est exécuté. Aucun média/audio n’est ouvert ni traité; aucun outil FFmpeg/audio/vidéo, API/Vast.ai, SSH, réseau, modèle, téléchargement ou GPU n’est utilisé.
- Le comportement réel des paramètres, arrondis, dépassements, caps, atomicité et sérialisation reste **`DEFERRED_USER`**; la readiness est **NON ÉVALUÉE**.
