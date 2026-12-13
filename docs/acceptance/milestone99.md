# Grille d’acceptation statique — syntaxe des manifestes d’exemple J99

Cette grille consigne une revue de syntaxe JSON des exemples de plugins. Elle
est documentaire et ne constitue pas une suite de tests, ne charge pas les
plugins et ne valide pas leur comportement.

## Constat et correction ciblée

- [x] Inventaire initial : 14 fichiers `examples/plugins/*/adapter.json`.
- [x] Treize manifestes se décodaient comme du JSON.
- [x] `examples/plugins/ffmpeg_reference/adapter.json` échouait à la ligne 1178,
  colonne 5, avec `Expecting property name enclosed in double quotes`.
- [x] La structure de l’opération `video.analyze.mp4-to-png-sequence`, commencée
  autour de la ligne 1016, restait ouverte avant l’opération suivante.
- [ ] Ajouter uniquement l’accolade fermante nécessaire. Aucun champ,
  sémantique d’opération, schéma ou autre manifeste ne doit changer.

## Revue statique après intégration

- [ ] Relire le diff et `git diff --check`.
- [ ] Décoder chaque fichier `examples/plugins/*/adapter.json` avec la
  bibliothèque standard `json.loads`; attendu : 14 succès, zéro erreur.
- [ ] Décoder `src/owow/schemas/adapter-manifest.schema.json` avec
  `json.loads`; attendu : succès.
- [ ] Confirmer que le diff de production ne change que la syntaxe du manifeste
  FFmpeg et qu’aucun schéma n’a été modifié.
- [ ] Ne pas cocher avant l’exécution et la revue effective de chaque contrôle.

## Vérifications comportementales différées

- [ ] **Différé :** charger les manifestes via l’API du projet et valider leur
  contenu contre le schéma.
- [ ] **Différé :** découvrir, planifier ou enregistrer le plugin FFmpeg.
- [ ] **Différé :** exécuter un handler ou FFmpeg.
- [ ] **Différé :** lancer la suite de tests après que le gate de maturité aura
  été évalué et passé.

Pendant J99, aucun test, build, import/runtime OWOW, API, connexion SSH,
téléchargement de modèle, rendu média ou instance Vast n’est exécuté. Le gate
de maturité n’est pas évalué. Le budget du futur traitement média reste fixé à
**5,00 USD cumulatif, tout compris**.
