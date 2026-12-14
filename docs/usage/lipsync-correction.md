# Plan de correction labiale segmenté (Jalon 155)

J155 définit un contrat versionné et neutre vis-à-vis du fournisseur pour
préparer et suivre des corrections labiales segment par segment. C'est une
description de plan et de provenance; elle ne rend pas de média et ne fournit
pas de modèle. Dans le manifeste, `implementation_available: false` signifie
qu'aucun moteur n'est utilisable ou activé. Aucun fournisseur, modèle,
paramètre ou segment n'est choisi par défaut; OWOW ne télécharge ni n'installe
de poids ou de dépendance.

## Plan explicite et provenance

Le plan versionné lie par SHA-256 les octets exacts des sources vidéo et audio
et désigne explicitement les segments concernés. Une liste vide, un segment
implicitement sélectionné ou une modification source ne peut pas être traité
comme un choix équivalent. La portée de chaque correction est segmentée afin
qu'une reprise puisse retraiter uniquement les segments choisis. Le contrat
du plan et du rapport est fermé et lié aux versions de ses formes JSON; les
empreintes identifient les octets retenus, mais ne prouvent ni leur
authenticité, ni leur origine, ni l'accord du titulaire des droits.

Les sources vidéo/audio restent immuables. Toute correction ultérieure crée
des artefacts dérivés distincts, qui gardent leur propre provenance et ne
remplacent pas silencieusement les originaux. Une modification de l'entrée ou
du plan invalide le résultat dérivé correspondant; il faut générer une
nouvelle sortie pour la portée de segments choisie.

## Trois évaluations différentes

Un score de synchronisation automatique décrit uniquement la mesure que le
futur moteur déclare et la portée réellement évaluée. Il ne prouve pas qu'une
personne a vérifié la vidéo, ni que les mouvements de bouche sont naturels ou
convaincants. La revue visuelle humaine doit rester séparée et rattachée à la
sortie exacte examinée. La qualité de chant, de voix, de mixage ou de musique
est encore un autre jugement; aucun score labial n'en tient lieu.

Le contrat ne garantit pas la synchronisation pour le rap français, le chant,
les paroles rapides, les accents, les prises de vue ou les personnes hors du
profil pris en charge par un éventuel moteur. Il ne détecte pas les phonèmes,
le sens des paroles ou l'intention artistique et ne promet pas que les
corrections soient perceptuellement bonnes. Toute implémentation future doit
déclarer explicitement son moteur, sa version, sa licence et les limites
mesurées; une licence du code ne confère pas automatiquement les droits sur
les poids, dépendances, identités ou contenus.

## Références de contrat

Les schémas versionnés et l'entrée manifeste correspondante définissent les
formats et propriétés normatifs. Cette page explique leur portée produit sans
les remplacer : l'implémentation demeure indisponible et les validations
comportementales sont **`DEFERRED_USER`**. Aucun moteur n'est exécuté dans le
cadre de J155.
