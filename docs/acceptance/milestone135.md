# J135 — décoder des fenêtres AAC ADTS vers PCM16

## Grille d’acceptation statique

| Critère | État statique | Preuve relue |
| --- | --- | --- |
| L’opération `audio.analyze.aac-adts-window-to-pcm16-wav` est déclarée dans le manifeste et liée à un handler enregistré; elle utilise un port d’entrée `audio/aac` / `aac` et un port de sortie `audio/wav` / `wav`. | ☑ Revue statique | `examples/plugins/ffmpeg_reference/adapter.json`; `examples/plugins/ffmpeg_reference/ffmpeg_reference/plugin.py` (`handlers`). |
| Le handler exige un seul artefact audio et confirme par ffprobe le format `aac`, un unique flux d’index 0 de type audio et le codec AAC; il ne se fie pas au suffixe ni au `media_type` déclarés. M4A/MP4 et les flux ambigus sont refusés par cette opération. | ☑ Revue statique | `_aac_adts_properties`, `_extract_aac_window_handler`; notes de prérequis du contrat et `docs/usage/audiovisual-bridge.md`. |
| Les paramètres sont strictement limités à `start_ms` (0–300 000), `duration_ms` (1–30 000), `sample_rate` (8 000–48 000) et `channels` (1 ou 2); aucun défaut ni paramètre supplémentaire n’est accepté. | ☑ Revue statique | `_validate_aac_window_parameters`; extension `owow.ffmpeg.parameters` dans `adapter.json`; guide audiovisuel. |
| Le début et la durée doivent correspondre à un nombre entier de frames à la cadence demandée; les valeurs non alignées sont refusées sans arrondi. Le début et la fin doivent aussi tenir dans la durée AAC mesurée et le plafond source de 300 s. | ☑ Revue statique | `_validate_aac_window_parameters`, `_aac_adts_properties`; `docs/usage/audiovisual-bridge.md`. |
| Les plafonds déclarés et vérifiés sont cohérents : source ≤128 MiB et ≤300 s, source ≤192 kHz et 8 canaux; fenêtre ≤30 s; sortie PCM ≤5 760 000 octets et WAV ≤8 MiB; métadonnées ≤1 MiB, un thread, 60 s de délai et 160 MiB temporaires. | ☑ Revue statique | Constantes et vérifications dans `plugin.py`; `resource_limits` du manifeste; guides audiovisuel et adaptateurs. |
| La sortie est un seul WAV RIFF/WAVE PCM entier 16 bits, mono/stéréo, qui doit contenir exactement le nombre demandé de frames. Une sortie vide, incomplète, excessive ou une fenêtre invalide ne doit pas être publiée comme résultat partiel. | ☑ Revue statique | `_pcm16_wav_header`, `_extract_aac_window_handler`; port `wav` et limites d’exécution dans `adapter.json`. |
| L’original est fourni en lecture seule et reste un artefact distinct. La conversion avec perte, la non-réversibilité, l’absence d’analyse musicale/transcription/amélioration et la désactivation du cache faute d’empreinte des binaires sont documentées. | ☑ Revue statique | Contrat `reversibility` et `execution` de `adapter.json`; `docs/usage/audiovisual-bridge.md`; `README.md`. |
| FFmpeg et ffprobe sont facultatifs, préinstallés et résolus à l’invocation du handler après consentement au plugin et approbation par opération. Les protocoles sont limités à `file`/`pipe`; aucune dépendance, installation, réseau, GPU ou téléchargement n’est ajouté. | ☑ Revue statique | Handler et `requirements`/`extensions` du manifeste; documentation du plugin FFmpeg. |
| Une piste longue est représentée par plusieurs étapes contiguës, avec un WAV par fenêtre et des paramètres/provenances distincts; la correction ou la reprise d’une fenêtre ne nécessite pas de remplacer la source ni les sorties voisines. Aucune sortie multi-fichier implicite n’est promise. | ☑ Revue statique | Notes du contrat dans `adapter.json`; `docs/usage/audiovisual-bridge.md`; `docs/usage/adapters.md`. |

## Scénarios comportementaux réservés

| Cas à valider ultérieurement | Résultat attendu | État |
| --- | --- | --- |
| ADTS valide, fenêtre alignée à l’intérieur de la durée mesurée | Un artefact WAV complet avec exactement les frames demandées; entrée inchangée. | `DEFERRED_USER` |
| Conteneur M4A/MP4 renommé `.aac`, flux non AAC, indice ou nombre de flux inattendu | Échec fermé, sans WAV publiable. | `DEFERRED_USER` |
| Paramètre manquant/supplémentaire, booléen à la place d’un entier, valeur hors plage ou fenêtre non alignée | Échec fermé avant publication; aucun arrondi temporel. | `DEFERRED_USER` |
| Fenêtre au-delà de la durée mesurée, fichier vide/malformé ou durée inconnue | Échec fermé; aucune troncature ou extension silencieuse. | `DEFERRED_USER` |
| Limite d’entrée, sortie PCM/WAV, métadonnées, espace temporaire ou délai dépassé | Arrêt/refus borné; aucune sortie partielle considérée comme finale. | `DEFERRED_USER` |
| Plusieurs fenêtres contiguës d’une même piste, puis reprise d’une seule étape | Artefacts distincts par fenêtre; la reprise ne remplace ni la source ni les autres sorties. | `DEFERRED_USER` |

## Limites de validation

- Cette grille et J135 ont fait l’objet d’une revue statique seulement; elle ne certifie pas le comportement du décodeur ni la compatibilité effective d’un fichier AAC particulier.
- Aucun test automatisé, build, installation, import ou runtime OWOW n’a été exécuté. Aucune commande FFmpeg/ffprobe n’a été lancée et aucun média utilisateur n’a été ouvert, lu ou traité.
- Aucun appel API/Vast.ai, SSH, téléchargement de modèle, accès GPU ou revue BrowserOS n’a été effectué; le jalon n’inclut pas d’interface.
- L’alignement exact des frames, les limites réelles, les erreurs, les sorties WAV et la reprise restent **`DEFERRED_USER`** pour la phase de tests concrets après achèvement explicite du développement.
- Readiness globale : **NON ÉVALUÉE**; gate fermé.
