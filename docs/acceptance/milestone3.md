# Revue d'acceptation — Jalon 3

## Portée et statut

Cette revue couvre les adaptateurs natifs texte/média et leur présentation,
intégrés dans `src/owow/adapters/` et `src/owow/presentation/adapters.py`.
Les constats ci-dessous proviennent uniquement de la lecture du code et de la
documentation. **Aucun adaptateur, sondage ou transformateur n'a été exécuté.**

Aucun test, script, build, CLI, serveur, projet, rendu, téléchargement, modèle
d'IA ou service VastAI n'a été lancé. Les validations de comportement restent
différées jusqu'à l'achèvement du framework et à la phase d'essais autorisée.

## Éléments inspectés statiquement

| Sujet | Preuve statique relevée | Ce qui reste à vérifier en exécution |
| --- | --- | --- |
| Opérations natives réellement reliées à des handlers | `native_text.py` définit dix fonctions et associe explicitement leurs identifiants dans `_NATIVE_HANDLERS` : statistiques texte, concaténation, analyse/assemblage/canonicalisation JSON, rapport/conversion/synthèse CSV, analyse SVG et génération de primitives SVG. `register_native_text_adapters()` fournit ces références au registre sans les appeler. | Les entrées, sorties, erreurs, tailles et résultats réels de chaque handler; le comportement au travers du planner et du stockage. Une entrée `implementation_available=true` et un handler référencé ne constituent pas une conversion exécutée. |
| Direction et pertes déclarées | Les contrats natifs ont chacun une direction `analyze`, `synthesize` ou `convert`, `reversible=false`, un profil `known_loss` et des pertes décrites. Les rapports d'analyse sont des dérivés; aucun inverse n'est créé automatiquement. Les pertes documentées couvrent notamment frontières de fragments, forme lexicale JSON, quoting/fins de ligne CSV et limites des primitives SVG. | L'exactitude des pertes déclarées sur les variantes d'entrée et la cohérence des opérations aller/retour lorsqu'elles seront planifiées. Les contrats de synthèse ne promettent pas de restituer l'entrée de l'analyse. |
| Bornes texte, JSON, CSV et SVG | Les handlers utilisent des lectures par blocs de 64 Kio. Les entrées bufferisées JSON plafonnent à 8 Mio, le CSV source à 2 Mio et le document SVG analysé à 16 Mio; la synthèse CSV et SVG prend une description JSON plafonnée à 8 Mio. Les sorties bufferisées sont plafonnées à 16 Mio. Les limites structurelles visibles comprennent 250 000 valeurs JSON, 250 000 nœuds SVG, 10 000 colonnes, 100 000 lignes et 1 000 000 cellules CSV, 1 000 primitives SVG et 1 000 fragments concaténés. | Ces limites n'ont pas été exercées avec des données à la frontière ni au-delà. Les opérations texte en flux n'annoncent pas de taille totale maximale : leurs lectures sont découpées, mais volume traité et durée ne sont pas bornés par cette seule propriété. |
| Sondage média réel | `media/probe.py` fournit `probe_media()` pour reconnaître par signature/structure certains PNG, JPEG, WAV, glTF JSON, GLB et STL. Il retourne des métadonnées et avertissements avec `probe_only=true`; les pixels, échantillons, buffers et géométrie ne sont pas décodés. Les extensions de nom ne servent jamais à identifier le contenu; les formats inconnus restent opaques. | La reconnaissance sur fichiers valides, tronqués, malformés et adversariaux; restauration de position des flux; exactitude des métadonnées et avertissements. La revue n'a lu aucun média. Un sondage positif ne certifie pas la validité complète du fichier. |
| Plafonds du sondage média | Le plafond d'appel est de 1 048 576 octets par défaut, au plus 8 388 608 octets, et au moins 32. Le lecteur borne à la fois les octets lus et l'offset inspecté. PNG/WAV/GLB et JPEG plafonnent aussi leur parcours structurel à 1 Mio; JPEG examine au plus 128 marqueurs, les parcours de chunks au plus 64. STL ASCII ne sonde que 65 536 octets. Un document glTF JSON doit tenir entièrement dans le budget pour être résumé. | Le budget effectif, les cas où un conteneur dépasse sa fenêtre de sondage, et les avertissements de troncature doivent être confirmés sur des flux; aucune mesure de temps ou de mémoire n'a été prise. |
| Portée des sondages par format | PNG : champs IHDR et noms de chunks observés, sans pixels/CRC. JPEG : dimensions si un SOF apparaît avant SOS dans la fenêtre. WAV : champs `fmt` et taille `data` déclarée, sans échantillons. glTF/GLB : sections JSON et comptes, sans buffers externes ni géométrie. STL binaire : taille déclarée et triangles déclarés; STL ASCII : facettes observées dans l'échantillon, pas maillage décodé. | Résistance aux variantes, structures incohérentes et données trompeuses. Les informations structurelles peuvent être partielles ou incorrectes pour un fichier incomplet; elles ne valent ni décodage ni analyse sémantique. |
| Formats image/audio/3D/vidéo sans convertisseur natif | `media_probe_manifest()` marque l'adaptateur `probe_only`; `image.decode-pixels`, `audio.decode-samples`, `scene3d.extract-geometry` et `video.render` sont déclarés `implementation_available=false`, `loaded=false`, avec dépendances facultatives Pillow, soundfile, trimesh, ffmpeg et blender. Aucun décodage vidéo n'est inclus au sondage. | L'installation et le chargement effectifs de plugins externes, leurs capacités, sécurité, coûts et conversions ne sont pas couverts et ne doivent pas être considérés comme disponibles. Aucune opération vidéo, rendu 3D, conversion CAO ou analyse sémantique n'est fournie par ce jalon. |
| Chargement paresseux et dépendances | L'import public `owow.adapters` diffère l'import du module natif jusqu'à l'appel explicite à `register_native_text_adapters()`. La découverte lit des manifestes JSON bornés à 1 Mio sans importer leur entrypoint; le registre conserve des références de handlers et ne les appelle pas à l'enregistrement. Les modules inspectés pour ces opérations s'appuient sur la bibliothèque standard. | L'absence d'import indirect dans toutes les combinaisons d'import et le comportement de tout entrypoint tiers doivent être vérifiés ultérieurement. Aucun plugin facultatif ni paquet de codec n'a été chargé. |
| Présentation et formats opaques | `presentation/adapters.py` formate les manifestes et contrats déjà fournis; il n'ouvre pas de fichiers, n'appelle pas `probe_media()` et ne charge pas d'adaptateur. Il affiche directions, ports, limites, capacités, pertes et disponibilité déclarée. La correspondance est faite sur les identifiants de formats, jamais sur une extension; sans déclaration correspondante, l'aperçu indique que le format reste opaque. | Le rendu de vrais manifestes, les diagnostics sur combinaisons mixtes et la cohérence entre ce résumé, le planner et les handlers doivent être vérifiés avec des données exécutées. L'aperçu ne prouve ni disponibilité sur la machine ni compatibilité d'un fichier. |
| Ressources, GPU et IA | Les opérations natives inspectées sont déterministes et fondées sur la bibliothèque standard; le code de sondage n'importe aucun décodeur, moteur de rendu, client réseau ou modèle. Les capacités des plugins facultatifs ne sont que déclarées dans les métadonnées. | Aucun audit automatique de dépendances, mesure RAM/CPU ou essai d'isolation n'a été lancé. Cela ne valide pas les ressources ou le comportement de futurs plugins externes. |

## Contrôles reportés

Après l'achèvement du framework, vérifier au minimum :

1. chaque opération native sur cas nominal, entrée invalide, flux tronqué,
   limite exacte et dépassement de limite;
2. que les handlers sont appelés uniquement sur action explicite, que les
   contrats sont inscrits dans la bonne direction et qu'aucun inverse implicite
   n'est inventé;
3. les lectures bornées, les sorties au plafond, les limites CSV/JSON/SVG et
   le comportement des opérations texte en flux sans taille totale déclarée;
4. les six sondages média sur contenus valides, malformés, tronqués et hors
   budget, y compris les extensions trompeuses et formats inconnus;
5. la cohérence entre contrat, pertes, limites, disponibilité déclarée,
   présentation et chemin réellement planifiable;
6. l'absence de chargement automatique de dépendances facultatives et la
   persistance d'un format inconnu comme artefact opaque;
7. que les capacités vidéo, décodage image/audio, extraction 3D/CAO et rendu
   restent bloqués tant qu'un plugin implémenté et explicitement activé n'existe
   pas.

Ces contrôles sont des objectifs à valider plus tard, pas des résultats acquis.
