# OWOW V2 — White Paper Architectural & Spécifications de Développement

**Version :** 2.0-blueprint  
**Statut :** Spécification maître prête pour implémentation autonome par agent (ChatGPT)  
**Héritage technique :** Fusion de `guomangu/owaw` (orchestration, vagues, checkpoints, handoff) et `guomangu/musicamical` (usine musicale modulaire, serveurs MCP, corridors spectraux, quality gates)  
**Cible opérationnelle :** Usine multimodale de création de contenu **Virtuel** (musique, clips, 2D, 3D, Shorts) et **Réel** (maquettes CAD compatibles SolidWorks, goodies imprimables 3D, textile, dossiers techniques industriels).

---

## 1. Vision Exécutive & Principes Fondateurs

**OWOW V2** transforme un poste local peu puissant, piloté par **ChatGPT** (en tant qu'architecte, chef de projet et développeur autonome) et connecté à une **NVIDIA RTX 3090 (24 Go VRAM) louée à la demande sur Vast.ai**, en un studio de production complet capable d'absorber **n'importe quelle demande créative ou produit** et d'en sortir :

1. **Des œuvres audiovisuelles cohérentes sur une chaîne** : morceaux masterisés, clips vidéo synchronisés au beat et aux phonèmes, avatars persistants, déclinaisons verticales et miniatures.
2. **Des produits physiques industrialisables** : maquettes 3D paramétriques exportables dans **SolidWorks** (`.step`, `.iges`), figurines/goodies prêts pour impression 3D (`.3mf`, `.stl`), visuels textiles haute définition / vectoriels (`.svg`, `.pdf` CMJN, `.dst` broderie) et **dossiers techniques complets (Tech Packs)** prêts à être envoyés à des fournisseurs ou ateliers.

### Les 5 invariants non négociables d'OWOW V2

| Principe | Description opérationnelle |
| :--- | :--- |
| **1. Point d'entrée universel (Any-Step Resume)** | La chaîne n'est jamais un tunnel rigide. Tout projet peut démarrer à `T1` (idée brute) ou reprendre à n'importe quelle étape (`T2`..`T9`) à partir d'assets déjà produits par l'équipe humaine ou une session précédente. |
| **2. Sanctuarisation du travail humain** | Tout fichier déposé par l'équipe est marqué `"owner": "human"` dans le manifeste. Aucun worker IA n'a le droit de l'écraser sans déverrouillage explicite ; la chaîne s'adapte autour de l'existant. |
| **3. Contrats JSON Pivots (Single Source of Truth)** | Chaque étape consomme et produit des artefacts normalisés validés par JSON Schema. Les moteurs IA sont interchangeables tant qu'ils respectent le contrat d'entrée/sortie. |
| **4. Compute Éphémère & Frugalité Locale** | Le PC local ne fait **aucune inférence lourde**. Il orchestre, versionne, assemble et valide. La RTX 3090 sur Vast.ai est louée, synchronisée, exploitée par lots optimisés pour 24 Go de VRAM, puis coupée automatiquement dès inactivité. |
| **5. Cohérence de Chaîne & Quality Gates** | Inspiré des `spectral_corridors.json` de `musicamical`, chaque domaine (audio, image, vidéo, 3D/CAD, print) dispose d'un verrou qualité automatisé qui rejette et relance de façon ciblée en cas de dérive. |

---

## 2. Topologie Matérielle & Architecture Distribuée 3-Tiers

L'architecture sépare strictement **l'intelligence stratégique**, **le stockage/orchestration locale** et **la puissance de calcul GPU**.

```text
+---------------------------------------------------------------------------+
| TIER 1 : CERVEAU & ARCHITECTE (ChatGPT — Modèles Payants)                 |
| - Planification, écriture de code (Python/Node/Strudel/CadQuery)          |
| - Découpage en vagues (wave-pipeline), audit multimodal, décisions QC     |
| - Pilote le PC local via Outils / MCP (owow-mcp-bridge / codex-executor)  |
+-------------------------------------+-------------------------------------+
                                      | Appels d'outils MCP / CLI locaux
                                      v
+---------------------------------------------------------------------------+
| TIER 2 : COCKPIT LOCAL (PC peu puissant — Windows/Linux/WSL)              |
| - Monorepo Git `owow-v2/` + dossiers `workspace/projects/<slug>/`         |
| - Contrats JSON, DAG Engine, Checkpoints (`neon-loop-checkpoint`)         |
| - Zone d'échange Équipe Humaine (`inputs_team/`)                          |
| - Outils CPU légers : FFmpeg, Strudel, CadQuery/OCCT, FreeCAD CLI,        |
|   WeasyPrint/Typst (Tech Packs), Vast.ai API Controller, Sync Engine      |
+-------------------------------------+-------------------------------------+
                                      | API Vast.ai + Tunnel SSH / HTTPS
                                      | + Sync incrémentale (rsync / S3-R2)
                                      v
+---------------------------------------------------------------------------+
| TIER 3 : USINE GPU DISTANTE (Vast.ai — 1x NVIDIA RTX 3090 24 Go VRAM)     |
| - Conteneur Docker `owow-gpu-worker` (FastAPI + ComfyUI Headless + Python)|
| - Gestionnaire de VRAM strict (1 famille de modèles chargée à la fois)    |
| - Volume/Cache modèles rapide (HuggingFace + LoRAs de chaîne)             |
| - Auto-shutdown sur inactivité (ex: 15 min) pour éviter toute facturation |
+---------------------------------------------------------------------------+
```

### 2.1 Protocole de pilotage de la RTX 3090 (Vast.ai)

Pour rester fiable, automatisable par ChatGPT et économique, le contrôleur `vast-manager` applique un cycle de vie déterministe :

1. **Pré-calcul des besoins (Batching)** : Avant d'allumer un GPU, le moteur DAG regroupe toutes les tâches GPU prêtes dans une file (`jobs_queue.json`) classées par **famille de modèles** (ex. : toutes les images FLUX d'abord, puis la 3D Hunyuan3D, puis la vidéo Wan). Cela évite de charger/décharger les poids inutilement et minimise le temps de location.
2. **Provisionnement filtré** : Requête sur l'API Vast.ai avec filtres stricts :
   - GPU : `RTX 3090` (24 Go VRAM), `reliability >= 0.98`, bande passante montante/descendante $\ge 500\text{ Mbps}$, disque NVMe $\ge 150\text{ Go}$, plafond horaire configurable (`MAX_VAST_PRICE_USD`).
   - Option stockage persistant : synchronisation des checkpoints/LoRAs de la chaîne depuis un bucket économique (Cloudflare R2 / Backblaze B2) plutôt que de tout re-télécharger depuis le PC local.
3. **Bootstrap & Healthcheck** : Démarrage du conteneur `owow-gpu-worker`, ouverture d'un tunnel SSH local (`localhost:8420 -> remote:8420`), vérification `/health` (`nvidia-smi`, espace disque, modèles présents).
4. **Exécution séquentielle à budget VRAM verrouillé** :
   - Chaque job respecte le plafond de sécurité :
     $$\text{VRAM}_{\text{pic}} \le 22.5\text{ Go}$$
   - Entre deux familles de modèles différentes, le worker exécute un purgeur strict (`gc.collect()`, `torch.cuda.empty_cache()`, `torch.cuda.ipc_collect()`, redémarrage propre du sous-processus worker si nécessaire).
5. **Sync-Down & Auto-Destruction** :
   - Dès qu'un job réussit, l'artefact est rapatrié sur le PC local (avec vérification de checksum SHA-256) et le checkpoint `dag_state.json` est mis à jour.
   - Un *watchdog* local et un *watchdog* interne au conteneur détruisent l'instance Vast.ai dès que la file est vide ou après $T_{\text{idle}} = 15\text{ min}$ sans heartbeat.

---

## 3. Moteur de Graphe Universel (DAG) & Reprise à Toute Étape

### 3.1 Capture Universelle de la Demande (Intent Router)

Toute demande arrivant dans OWOW V2 (phrase libre, brief client, fichier audio, croquis sur papier photographié, modèle `.glb`, demande de t-shirt ou de figurine) passe par le module `T0/intake_router` piloté par ChatGPT. Celui-ci produit un **`project_manifest.json`** qui active uniquement les branches nécessaires du DAG :

| Type de demande entrante | Branches activées automatiquement | Exemple de point d'entrée |
| :--- | :--- | :--- |
| « Crée un clip complet de zéro pour la chaîne » | `T1 -> T2 -> T3 -> T4 -> (T5A) -> T6 -> T7 -> T8` | `T1` |
| « Mon équipe a déjà mixé le son, fais le clip et les Shorts » | Détection `master_final.wav` (`human`) -> saute `T2` -> `T3 -> T4 -> T6 -> T7 -> T8` | `T3` |
| « Voici nos keyframes 2D + la piste voix, anime et monte » | Détection `keyframes/` + `vocals_dry.wav` -> `T3 -> T6 -> T7 -> T8` | `T6` |
| « Transforme le personnage du clip en figurine imprimable 3D + porte-clés SolidWorks + 3 t-shirts » | Réutilise `style_bible/` + `character_sheet` -> `T4 (Print) -> T5B (CAD/3D) -> T9 (Tech Packs)` | `T4` / `T5B` |
| « Voici un plan/croquis d'objet physique, génère le STEP SolidWorks et le dossier usine » | `T1 (Spec produit) -> T5B (CadQuery/FreeCAD) -> T9 (Plans cotés + BOM)` | `T5B` |
| « Voici une vidéo déjà tournée, nettoie, upscale 4K et découpe 5 Reels » | Détection `inputs_team/raw_video.mp4` -> `T7 -> T8` | `T7` |

### 3.2 Règle de Résolution d'État (Comment reprendre sans jamais rien casser)

À chaque exécution (`owow run <project_slug>`), le moteur DAG parcourt les nœuds dans l'ordre topologique :

1. **Inspection du disque** : scanne `inputs_team/` et les dossiers d'artefacts du projet.
2. **Calcul des empreintes (SHA-256)** : compare les hash actuels aux entrées enregistrées dans `dag_state.json`.
3. **Décision par nœud** :
   - `LOCKED_HUMAN` : le fichier provient de l'équipe humaine -> **ne jamais régénérer**, statut `COMPLETED`, propagation en aval.
   - `CACHE_HIT` : l'artefact IA existe, ses entrées n'ont pas changé et son Quality Gate est `PASS` -> **sauter le nœud**.
   - `STALE_OR_MISSING` : artefact absent, entrée modifiée ou QC `FAIL` -> **planifier dans la vague d'exécution** (local CPU ou file GPU Vast.ai).

### 3.3 Contrats JSON Pivots (Schemas de Référence)

#### A. `project_manifest.json` (Point d'ancrage du projet)

```json
{
  "schema_version": "2.0.0",
  "project_id": "2026_eclipse_cyber_01",
  "brand_profile_id": "chaine_principale_v1",
  "title": "Eclipse de Néon",
  "enabled_tracks": ["audio", "video_clip", "social_shorts", "merch_textile", "goodies_cad"],
  "targets": {
    "audio": { "bpm": 128, "key": "F minor", "duration_sec": 150, "lufs_target": -14.0 },
    "video": { "aspect_ratio": "16:9", "resolution": "3840x2160", "fps": 24, "style_lora": "brand_noir_v2.safetensors" },
    "merch": [
      { "sku": "ECL-TEE-001", "type": "tshirt_oversize", "print_method": "DTG", "gsm": 240 },
      { "sku": "ECL-FIG-001", "type": "collectible_figurine", "height_mm": 120, "process": "SLA_resin" },
      { "sku": "ECL-KEY-001", "type": "metal_keychain", "format_export": ["STEP", "DXF", "PDF"], "material": "zinc_alloy" }
    ]
  },
  "human_overrides": [
    { "artifact_key": "audio.master_final", "path": "inputs_team/master_final.wav", "sha256": "...", "locked": true }
  ]
}
```

#### B. `timeline_sync.json` (Pont universel Audio -> Montage / Animation / Lip-Sync)

```json
{
  "schema_version": "2.0.0",
  "audio_source": "artifacts/T2_audio/master_final.wav",
  "bpm": 128.0,
  "duration_sec": 150.24,
  "beats": [0.468, 0.937, 1.406],
  "downbeats": [0.468, 2.343, 4.218],
  "sections": [
    { "label": "intro", "start": 0.0, "end": 15.0, "energy_avg": 0.32 },
    { "label": "verse_1", "start": 15.0, "end": 45.0, "energy_avg": 0.61 },
    { "label": "chorus_1", "start": 45.0, "end": 75.0, "energy_avg": 0.94 }
  ],
  "words": [
    { "word": "Minuit", "start": 15.12, "end": 15.58, "phonemes": ["m", "i", "n", "y", "i"], "speaker": "lead_vocal" }
  ],
  "shot_cut_grid": [
    { "shot_id": "shot_001", "start": 0.0, "end": 3.75, "beat_aligned": true, "camera_energy": "low", "lipsync_required": false }
  ]
}
```

#### C. `product_spec.json` (Pont Universel Virtuel -> Réel / CAD / Tech Pack)

```json
{
  "schema_version": "2.0.0",
  "sku": "ECL-KEY-001",
  "category": "hard_goodie_cad",
  "cad_engine": "cadquery",
  "units": "mm",
  "bounding_box_mm": { "x": 45.0, "y": 45.0, "z": 4.0 },
  "tolerances": { "general_iso": "ISO 2768-m", "hole_diameter_tol_mm": 0.1 },
  "materials": [
    { "part": "body", "material": "Zamak 5 (Zinc Alloy)", "finish": "Matte Black Electroplating" },
    { "part": "inlay", "material": "Soft Enamel", "pantone": "Pantone 2665 C" }
  ],
  "exports_required": ["STEP", "IGES", "STL", "3MF", "DXF", "ISO_DRAWING_PDF", "TECHPACK_PDF"],
  "dfm_rules": { "min_wall_mm": 1.2, "min_emboss_mm": 0.4, "draft_angle_deg": 2.0, "ring_hole_mm": 4.0 }
}
```

---

## 4. Chaîne Temporelle Complète & Matrice des Modèles (T0 à T9)

Tous les modèles marqués **[3090]** sont sélectionnés et quantifiés pour fonctionner confortablement dans les **24 Go de VRAM** d'une RTX 3090 sur Vast.ai. Les modules **[CPU Local]** tournent directement sur le poste local peu puissant.

### T0 — Logistique, Orchestration & Mémoire de Marque (Transverse)

| Rôle | Exécution | Modèle / Outil | Fonction exacte |
| :--- | :--- | :--- | :--- |
| **Orchestrateur & Architecte** | Cloud (ChatGPT) | **ChatGPT (Modèles payants)** via `owow-mcp-bridge` | Analyse les demandes, écrit le code (Strudel, Python, CadQuery, FFmpeg), pilote les vagues (`wave-pipeline`) et arbitre les rejets QC |
| **Mémoire Texte & Lore** | [CPU Local] | **BGE-M3** (ONNX/CPU) ou SQLite + embeddings | Maintient la cohérence narrative, du vocabulaire et des SKU de toute la chaîne |
| **Corridor Visuel (Brand Lock)** | [3090] / [CPU] | **SigLIP** (`google/siglip-so400m`) | Calcule la distance cosinus entre chaque image/plan et la `style_bible/` |
| **Corridor Audio** | [CPU Local] / [3090] | **LAION-CLAP** (`musicamical/audio-index`) | Garantit la cohérence timbrale entre samples, synthés et masters |

### T1 — Capture Universelle, Scénario & Spécifications

| Sous-opération | Exécution | Modèle / Outil | Artefacts Pivots |
| :--- | :--- | :--- | :--- |
| Analyse brief / paroles / storyboard / specs produits | Cloud (ChatGPT) | **ChatGPT** (raisonnement + vision si croquis/photos d'équipe) | `project_manifest.json`, `lyrics.json`, `song_blueprint.json`, `storyboard.json`, `product_spec.json` |

### T2 — Usine Audio & Musique (Moteur `musicamical` étendu)

| Étape | Sous-opération | Exécution | Modèles / Outils | Artefacts Pivots |
| :--- | :--- | :--- | :--- | :--- |
| **T2a** | Composition symbolique, samples, SFZ, arrangement | [CPU Local] | **Moteur `musicamical`** (`strudel_to_score_ir.py`, `palette_builder.py`, `song_builder.py`, `sfz_render.py`, Gridline/VST) | `composition.strudel`, `score_ir.json`, `arrangement_plan.json`, `projet.gridline` |
| **T2b** | Audio génératif complémentaire (stems organiques, nappes, SFX) | [3090] | **ACE-Step** (musique structurée rapide, ~6 Go VRAM), **YuE** (chanson complète quantifiée), **Stable Audio Open 1.0** (textures/boucles) | `stems_raw/*.wav`, `sfx_bank/*.wav` |
| **T2c** | Voix, chant MIDI & verrouillage d'identité vocale | [3090] + [CPU] | **DiffSinger** (via `mcp-servers/vocaloid`), **F5-TTS / CosyVoice 2 / Chatterbox** (voix parlée/rap), **RVC v2** ou **Seed-VC** (timbre d'artiste fixe) | `vocals_dry.wav`, `vocals_aligned.mid` |
| **T2d** | Démixage, Reverse-Engineering & Mix Quality Gate | [3090] + [CPU] | **BS-RoFormer** / **HTDemucs** (stems), **Basic Pitch** / **RMVPE** (MIDI/pitch), `musicamical/audio-analyzer` (`math_mix_solver.py`, `deep_diagnostics.py`) + **Qwen2.5-Omni-7B** (écoute critique) | `master_final.wav`, `stems_mixed/*.wav`, `audio_qc_report.json` |

### T3 — Pont Temporel Audio -> Visuel

| Sous-opération | Exécution | Modèles / Outils | Artefacts Pivots |
| :--- | :--- | :--- | :--- |
| Alignement mot/phonème exact (FR/EN/multilingue) | [3090] | **WhisperX** (Whisper Large-v3-Turbo + alignement forcé Wav2Vec2) | `lyrics_aligned.json` |
| Structure musicale, beats, downbeats, drops | [3090] / [CPU] | **All-In-One (`allin1`)** + **Beat This!** + Librosa RMS/onset | `timeline_sync.json` |

### T4 — Direction Artistique 2D, Identity Lock & Assets Print

| Étape | Sous-opération | Exécution | Modèles / Outils | Artefacts Pivots |
| :--- | :--- | :--- | :--- | :--- |
| **T4a** | Keyframes début/fin de plan, décors, *character turnarounds*, artworks merch | [3090] | **FLUX.1 [dev]** (FP8/GGUF Q8, ~14 Go VRAM), **HiDream-I1**, **SDXL / Illustrious** (si esthétique anime/illustration) | `style_bible/`, `keyframes/shot_XXX_start.png` & `_end.png`, `merch_artworks/*.png` |
| **T4b** | Identité persistante, édition cohérente, relighting, détourage | [3090] | **PuLID-FLUX** (visage), **IP-Adapter**, **LoRA de chaîne** (entraînés sur 3090 via **AI-Toolkit**), **FLUX.1 Kontext** (édition multi-vues), **IC-Light** (éclairage), **SAM 2** + **BiRefNet** (détourage alpha ultra-propre) | `character_loras/*.safetensors`, `assets_alpha/*.png` |
| **T4c** | Vectorisation & Préparation Print/Logos | [CPU Local] | **VTracer** / **Potrace** (raster -> SVG propre), **Inkscape CLI** (conversion profils CMJN/PDF), **Pillow/ImageMagick** | `vectors/*.svg`, `print_ready/*.pdf`, `print_ready/*_300dpi.png` |

### T5 — Usine 3D Double Voie (Animation Virtuelle + CAD Industriel SolidWorks-Ready)

| Voie | Sous-opération | Exécution | Modèles / Outils | Artefacts Pivots |
| :--- | :--- | :--- | :--- | :--- |
| **T5A — 3D Artistique (Clips & Scènes)** | Image -> Mesh PBR, profondeur, caméras, rigging & mocap | [3090] + [CPU] | **Hunyuan3D 2.0** ou **TRELLIS** (image -> `.glb` PBR), **Depth Anything V2** & **VGGT**, **UniRig** (auto-rigging), **GVHMR** (vidéo -> motion `.bvh`/`.fbx`), **Blender Headless (`bpy`)** (scènes, éclairages, passes Depth/Normal/Canny) | `assets_3d/*.glb`, `scenes_3d/*.blend`, `control_passes/shot_XXX/*.png` |
| **T5B — 3D Industrielle & CAD (Goodies, SolidWorks, Impression 3D)** | Modélisation paramétrique B-Rep exacte, réparation de maillages, DFM & slicing | [CPU Local] | **CadQuery** & **build123d** (Python sur noyau **OpenCASCADE / OCCT**), **FreeCAD Headless** (Python + TechDraw), **OpenSCAD**, **Trimesh / PyMeshLab** (manifold, évidage, découpe avec tenons/mortaises), **PrusaSlicer / OrcaSlicer CLI** (validation impression) | `cad_src/*.py`, `exports_cad/*.step`, `*.iges`, `*.dxf`, `exports_3dprint/*.3mf`, `*.stl`, `dfm_report.json` |

### T6 — Génération Vidéo, Lip-Sync & Foley (Optimisé RTX 3090 24 Go)

| Étape | Sous-opération | Exécution | Modèles / Outils (Optimisation 24 Go) | Artefacts Pivots |
| :--- | :--- | :--- | :--- | :--- |
| **T6a** | Génération vidéo contrôlée (I2V, First-to-Last Frame, V2V guidé par passes 3D) | [3090] | **Wan 2.1 / Wan 2.2 (14B GGUF Q4_K_M / FP8 + CPU offload + SageAttention)** incluant **Wan VACE** (contrôle unifié Depth/Pose/Inpaint), **LTX-Video** (prévisualisation rapide en quelques secondes), **FramePack** (plans longs cohérents en $\le 12\text{ Go}$ VRAM) | `shots_raw/shot_XXX.mp4` |
| **T6b** | Lip-Sync & jeu facial sur chant/rap | [3090] | **LatentSync** ou **Sonic** (synchronisation labiale haute précision sur `vocals_dry.wav`), **LivePortrait** (micro-expressions), **EchoMimic V2** (tête + buste) | `shots_lipsync/shot_XXX.mp4` |
| **T6c** | Bruitages vidéo diégétiques (Foley) | [3090] | **MMAudio** (Video-to-Audio direct, ~8 Go VRAM) ou **TangoFlux** | `foley_tracks/shot_XXX_sfx.wav` |

### T7 — Post-Production, Montage Déterministe & Quality Gate Visuel

| Étape | Sous-opération | Exécution | Modèles / Outils | Artefacts Pivots |
| :--- | :--- | :--- | :--- | :--- |
| **T7a** | Upscale 4K, fluidification FPS, nettoyage d'artefacts | [3090] | **SeedVR2** (upscale vidéo diffusion) ou **Real-ESRGAN / 4x-UltraSharp**, **RIFE** (interpolation FPS / slow-mo), **ProPainter** (inpainting vidéo) | `shots_4k/shot_XXX_4k.mp4` |
| **T7b** | Montage rythmique déterministe, étalonnage LUT & mixage final | [CPU Local] | **OpenTimelineIO (`.otio`)** + **FFmpeg** (filtres, transitions beat-synced, LUT `.cube`, mix master + foley) / **Blender VSE** | `edit_timeline.otio`, `clip_master_4k.mp4` |
| **T7c** | Audit Qualité Visuel (Visual QC Gate) | [3090] / Cloud | **Qwen2.5-VL-7B** (local 3090) ou **ChatGPT Vision** + **SigLIP** (détection mains cassées, dérive de visage, désynchro labiale, hors-charte -> relance ciblée du plan uniquement) | `visual_qc_report.json` |

### T8 — Packaging Digital & Distribution Multi-Format

| Sous-opération | Exécution | Modèles / Outils | Artefacts Pivots |
| :--- | :--- | :--- | :--- |
| Miniatures à typographie propre | [3090] | **FLUX.1 [dev]** / **Qwen-Image** + composition SVG/HTML-to-PNG | `release_pack/thumbnail_16x9.png` |
| Déclinaisons 9:16 (Shorts / Reels / TikTok) avec suivi du sujet | [3090] / [CPU] | **YOLO11** (tracking sujet dynamique) + **FFmpeg** + sous-titres karaoké `.ass` générés depuis `timeline_sync.json` | `release_pack/shorts/*.mp4`, `subtitles/*.srt`, `*.ass` |
| SEO, chapitrage & calendrier de sortie | Cloud (ChatGPT) | **ChatGPT** | `release_pack/metadata.json` |

### T9 — Industrialisation Merch, Textile, Goodies & Dossiers Techniques (Tech Packs)

| Sous-opération | Exécution | Outils (100 % automatisables CPU / Blender) | Artefacts Pivots |
| :--- | :--- | :--- | :--- |
| **Plans 2D cotés normalisés (ISO/ANSI)** | [CPU Local] | **FreeCAD TechDraw Headless** / **CadQuery SVG** / **`ezdxf`** (vues face/dessus/droite/isométrique, cotes, tolérances, cartouche technique) | `techpacks/<sku>/drawing_iso.pdf`, `drawing.dxf` |
| **Prêt-à-imprimer Textile & Broderie** | [CPU Local] | **Inkscape CLI** + **Ghostscript** (PDF/X-4 CMJN, $300\text{ DPI}$), **Ink/Stitch CLI** (conversion vectorielle vers fichiers broderie `.dst` / `.pes`) | `techpacks/<sku>/print_front_300dpi.png`, `embroidery.dst` |
| **Mockups 3D Produits & Packaging** | [CPU Local] / [3090] | **Blender Headless** (scènes studio pré-configurées : t-shirt, hoodie, casquette, figurine, porte-clés, boîte packaging) | `techpacks/<sku>/mockups/*.png`, `turntable.mp4` |
| **Dossier Technique Usine (Tech Pack)** | [CPU Local] + ChatGPT | **Typst** ou **WeasyPrint** (HTML/CSS -> PDF industriel) compilant BOM, tailles, codes Pantone/CMJN/HEX, matériaux, tolérances, packaging et checklist QC fournisseur | `techpacks/<sku>/TECHPACK_<sku>.pdf`, `bom.csv` |

---

## 5. Deep-Dive : La Chaîne « Du Virtuel au Réel » (SolidWorks, Goodies & Textile)

Cette section détaille le maillon clé ajouté dans OWOW V2 : la capacité de passer d'un univers créatif (un logo, un personnage, un objet d'un clip ou une demande client) à des **fichiers industriels exploitables sans retouche manuelle dans SolidWorks, en impression 3D ou en atelier textile**.

### 5.1 Pourquoi le « Code-to-CAD » (OpenCASCADE) est l'arme absolue avec ChatGPT

Les générateurs 3D IA (Hunyuan3D, TRELLIS) produisent des **maillages polygonaux (`.glb`/`.obj`)**, parfaits pour l'animation ou les figurines organiques, mais **inutilisables tels quels pour la mécanique de précision dans SolidWorks** (surfaces triangulées imprécises, pas d'arêtes exactes, pas de tolérances).

OWOW V2 résout ce problème avec une **architecture 3D bi-moteur** :

1. **Voie Mécanique & Goodies Précis (`Code-to-CAD`)** :
   - ChatGPT génère un script Python paramétrique en **CadQuery** ou **build123d** (tous deux basés sur le noyau CAO industriel open-source **OpenCASCADE / OCCT**, le même noyau que FreeCAD).
   - Ce script est exécuté en local sur le PC (quelques secondes sur CPU) pour générer une géométrie **B-Rep exacte** (surfaces mathématiques NURBS/analytiques).
   - Export natif sans perte en **STEP AP214/AP242 (`.step`)** et **IGES (`.iges`)** : à l'ouverture dans **SolidWorks**, les cylindres sont de vrais cylindres, les congés de vrais congés, les alésages ont des diamètres exacts au centième de millimètre.
   - Exemples couverts automatiquement : porte-clés métal/émail, coques, boîtiers électroniques, trophées, présentoirs, badges, moules, pièces mécaniques, packagings rigides.
2. **Voie Organique & Collectibles (`AI-Mesh -> DFM -> 3MF/STL`)** :
   - Pour les personnages, bustes et figurines organiques : `FLUX.1` (planches multi-vues face/profil/dos) -> `Hunyuan3D 2.0 / TRELLIS` sur la 3090 -> script automatique `cad_mesh_doctor.py` (`PyMeshLab` + `Trimesh` + `Blender bpy`).
   - Le script vérifie et corrige automatiquement : fermeture étanche (*watertight manifold*), orientation des normales, mise à l'échelle millimétrique exacte, socle plat d'adhérence, évidage interne (*hollowing*) avec épaisseur de paroi $e \ge 2.0\text{ mm}$ pour économiser la résine, perçage de trous de drainage, et découpe optionnelle en plusieurs pièces avec clés d'emboîtement (jeu fonctionnel de $0.2\text{ mm}$).
   - Validation finale par **PrusaSlicer / OrcaSlicer CLI** qui vérifie l'imprimabilité et calcule le poids de matière et le coût estimé.

### 5.2 Pipeline Textile & Sérigraphie / DTG / Broderie

Pour les t-shirts, hoodies, tote bags et casquettes :

1. **Dimensionnement physique exact** : Pour une zone d'impression poitrine/dos de largeur $W_{\text{cm}}$ et hauteur $H_{\text{cm}}$ à $300\text{ DPI}$, le pipeline garantit une résolution minimale de :
   $$W_{\text{px}} = \left\lceil \frac{W_{\text{cm}}}{2.54} \times 300 \right\rceil, \qquad H_{\text{px}} = \left\lceil \frac{H_{\text{cm}}}{2.54} \times 300 \right\rceil$$
   (ex. : $35\text{ cm} \times 45\text{ cm} \implies 4134 \times 5315\text{ px}$ obtenu via `FLUX.1` + détourage `BiRefNet` + upscale `Real-ESRGAN`).
2. **Séparation par procédé** :
   - **DTG (Impression directe)** : PNG 16-bit transparent sRGB/CMJN sans demi-teintes parasites sur les bords (nettoyage alpha strict).
   - **Sérigraphie (Screenprint)** : quantification des couleurs ($N \le 6$ tons directs), vectorisation `VTracer`, mappage automatique vers la table **Pantone Solid Coated** la plus proche en espace couleur $\Delta E_{2000}$ (CIELAB).
   - **Broderie** : simplification vectorielle SVG + export `.dst` via **Ink/Stitch CLI** avec vérification de densité de points.
3. **Mockups 3D & Patrons** : Projection automatique sur des gabarits Blender calibrés (coupes boxy, oversize, hoodie) pour générer des visuels e-commerce photoréalistes avant même le premier prototype.

### 5.3 Anatomie du Tech Pack Industriel Automatisé (`TECHPACK_<sku>.pdf`)

Généré automatiquement en `T9` via **Typst / WeasyPrint**, chaque Tech Pack contient :

- **Page 1 — Fiche d'Identité Produit & Rendus** : SKU, version, rendus 3D multi-angles (face, dos, isométrique), fiche de révision.
- **Page 2 — Plan Coté Normalisé (CAD / Placement Textile)** : vues techniques cotées en mm (export FreeCAD TechDraw / SVG) avec tolérances ISO 2768 ou cotes de placement sur vêtement (distance col, largeur motif).
- **Page 3 — Nomenclature (BOM) & Matériaux** : liste des composants, références matières (grammage GSM, alliage, résine, encre), finitions, codes couleurs **Pantone / CMJN / HEX**.
- **Page 4 — Tableau des Tailles & Gradation (Textile) ou Paramètres Fabrication (3D/Usinage)** : mensurations XS -> XXL ou paramètres d'impression/injection/CNC + étiquetage/packaging.
- **Page 5 — Checklist Contrôle Qualité Fournisseur (AQL)** : points d'inspection obligatoires avant expédition.

---

## 6. Architecture Logicielle Cible du Monorepo `owow-v2/`

L'arborescence ci-dessous est conçue pour que ChatGPT puisse **réutiliser directement** les fondations éprouvées de `owaw` et `musicamical` sans repartir de zéro.

```text
owow-v2/
├── README.md
├── .env.example                       # Clés Vast.ai, S3/R2, HuggingFace, chemins locaux
├── brand_bibles/                      # Cohérence inter-vidéos & inter-produits
│   └── default_channel/
│       ├── brand_bible.json           # Lore, palette Pantone/HEX, typographies, ton
│       ├── visual_corridors.npz       # Embeddings SigLIP de référence
│       ├── spectral_corridors.json    # Hérité de musicamical
│       └── loras/                     # LoRAs personnages & styles
│
├── orchestrator/                      # Évolution directe de `owaw/`
│   ├── bin/
│   │   ├── owow-doctor                # Diagnostic local + Vast.ai + CAD + Audio
│   │   ├── owow-run                   # Exécuteur de DAG universel (reprise à toute étape)
│   │   ├── owow-vast                  # CLI cycle de vie RTX 3090 (up/status/sync/down)
│   │   ├── owow-handoff               # Hérité de neon-handoff
│   │   └── owow-checkpoint            # Hérité de neon-loop-checkpoint
│   ├── core/
│   │   ├── dag_engine.py              # Résolution topologique, hash SHA-256, protection human
│   │   ├── intake_router.py           # Capture universelle -> project_manifest.json
│   │   ├── vast_controller.py         # API Vast.ai + SSH tunnel + rsync/R2 + auto-shutdown
│   │   └── job_scheduler.py           # Regroupement batch par famille de modèles (VRAM)
│   └── mcp-bridge/                    # Serveur MCP unique exposé à ChatGPT
│       ├── server.mjs                 # Adapté de owaw/plugins/codex-executor/server/
│       ├── wave-pipeline.mjs          # Orchestration par vagues
│       └── tools/                     # Outils MCP (voir section 6.1)
│
├── engines/                           # Moteurs spécialisés (tous pilotables en CLI/JSON)
│   ├── audio_musicamical/             # Intégration directe du repo `guomangu/musicamical`
│   ├── audio_sync/                    # Wrapper T3 (WhisperX + allin1 -> timeline_sync.json)
│   ├── visual_2d_video/               # Builders de workflows ComfyUI JSON (T4, T6, T7a)
│   ├── cad_3d_real/                   # Moteur T5B (CadQuery, build123d, FreeCAD, PyMeshLab)
│   │   ├── cad_compiler.py            # Exécute .py -> STEP / IGES / DXF / STL / 3MF
│   │   ├── mesh_dfm_doctor.py         # Réparation manifold, hollowing, Slicer CLI check
│   │   └── techdraw_exporter.py       # FreeCAD Headless -> plans 2D cotés ISO PDF/DXF
│   ├── video_editor/                  # Montage déterministe T7b (OTIO + FFmpeg + YOLO11)
│   └── techpack_factory/              # Moteur T9 (Typst/WeasyPrint, Pantone ΔE, Ink/Stitch)
│       ├── templates/                 # Gabarits PDF Tech Packs (Textile, Goodies, Packaging)
│       ├── blender_mockups/           # Scènes Blender studio headless (.blend)
│       └── build_techpack.py
│
├── gpu-worker/                        # Image Docker déployée sur la RTX 3090 Vast.ai
│   ├── Dockerfile                     # CUDA 12.4 + PyTorch + ComfyUI + SageAttention + FastAPI
│   ├── worker_api.py                  # API FastAPI (/health, /jobs/submit, /jobs/{id}, /purge)
│   ├── vram_manager.py                # Verrouillage strict <= 22.5 Go + déchargement propre
│   ├── model_registry.yaml            # Catalogue des modèles quantifiés 3090 + URLs HF/R2
│   └── runners/                       # Runners isolés (audio_gen, whisperx, flux, hunyuan3d, wan, lipsync, upscale, qc_vlm)
│
├── schemas/                           # Contrats JSON Schema stricts (T0 à T9)
│   ├── project_manifest.schema.json
│   ├── dag_state.schema.json
│   ├── timeline_sync.schema.json
│   ├── storyboard.schema.json
│   ├── product_spec.schema.json
│   └── qc_report.schema.json
│
└── workspace/
    └── projects/
        └── <project_slug>/
            ├── project_manifest.json
            ├── dag_state.json
            ├── inputs_team/           # ZONE SACRÉE : tout fichier humain déposé ici est prioritaire
            ├── artifacts/
            │   ├── T1_concept/
            │   ├── T2_audio/
            │   ├── T3_sync/
            │   ├── T4_visual_2d/
            │   ├── T5A_3d_art/
            │   ├── T5B_cad_real/      # .step (SolidWorks), .iges, .3mf, .stl, .dxf
            │   ├── T6_video_shots/
            │   ├── T7_edit_master/
            │   ├── T8_distribution/
            │   └── T9_techpacks/      # PDF Tech Packs, BOM, print 300 DPI, mockups
            └── reports/               # Tous les rapports QC (audio, visuel, DFM, print)
```

### 6.1 Catalogue des Outils MCP exposés à ChatGPT (`owow-mcp-bridge`)

ChatGPT pilote l'ensemble de l'usine locale et distante via un jeu minimal et complet d'outils MCP :

| Outil MCP | Rôle |
| :--- | :--- |
| `owow_project_init` | Initialise un nouveau dossier projet à partir d'une demande brute et scanne `inputs_team/`. |
| `owow_dag_status` | Retourne l'état exact de chaque étape (`LOCKED_HUMAN`, `CACHE_HIT`, `PENDING`, `FAILED`) et le plan de reprise minimal. |
| `owow_human_register` | Enregistre/verrouille un ou plusieurs fichiers apportés par l'équipe comme point d'entrée officiel d'une étape. |
| `owow_vast_control` | Actions `search_offers`, `up`, `status`, `sync_push`, `sync_pull`, `down` sur la RTX 3090 Vast.ai avec garde-fou budgétaire. |
| `owow_gpu_dispatch` | Envoie un lot de jobs (FLUX, Wan, Hunyuan3D, WhisperX, LatentSync, Upscale) au worker RTX 3090 avec regroupement VRAM. |
| `owow_audio_musicamical` | Délègue directement aux pipelines/MCP de `musicamical` (Strudel, samples, rendu, mix solver, audit). |
| `owow_cad_build` | Exécute un script `CadQuery`/`build123d` ou `mesh_dfm_doctor`, génère `STEP/IGES/3MF/DXF` et lance la vérification DFM. |
| `owow_video_assemble` | Exécute le montage déterministe FFmpeg/OTIO synchronisé sur `timeline_sync.json` + export 16:9 et 9:16. |
| `owow_techpack_generate` | Compile plans cotés ISO, BOM, mockups Blender, fichiers print 300 DPI et le `TECHPACK_<sku>.pdf` final. |
| `owow_qc_audit` | Exécute les Quality Gates (Audio, Visuel SigLIP/VLM, DFM CAD, Print DPI/CMJN) et génère les tickets de relance ciblée. |

### 6.2 Matrice VRAM Stricte pour la RTX 3090 (24 Go)

Le `vram_manager.py` sur Vast.ai interdit toute cohabitation de modèles lourds et applique les profils suivants :

| Profil GPU | Modèles chargés | Quantification / Optimisation | Pic VRAM visé |
| :--- | :--- | :--- | :--- |
| `PROFILE_AUDIO_GEN` | ACE-Step / Stable Audio / BS-RoFormer / RVC | FP16 | $6 - 10\text{ Go}$ |
| `PROFILE_SYNC` | WhisperX Large-v3-Turbo + allin1 | FP16 / INT8 | $6 - 8\text{ Go}$ |
| `PROFILE_IMG_2D` | FLUX.1 [dev] + PuLID / Kontext + BiRefNet | FP8 ou GGUF Q8_0 + T5-XXL Q4 | $15 - 19\text{ Go}$ |
| `PROFILE_3D_GEN` | Hunyuan3D 2.0 (Shape + Texture) ou TRELLIS | FP16 + sequential offload | $16 - 21\text{ Go}$ |
| `PROFILE_VIDEO_WAN` | Wan 2.1 / 2.2 14B (I2V / VACE) | GGUF Q4_K_M / FP8 + CPU offload + SageAttention | $18 - 22\text{ Go}$ |
| `PROFILE_VIDEO_LONG` | FramePack / LTX-Video | FP8 / BF16 | $8 - 14\text{ Go}$ |
| `PROFILE_LIPSYNC` | LatentSync / Sonic + LivePortrait | FP16 | $10 - 15\text{ Go}$ |
| `PROFILE_POST_QC` | SeedVR2 / Real-ESRGAN + RIFE + Qwen2.5-VL-7B | FP16 / 4-bit (VLM) | $12 - 18\text{ Go}$ |

---

## 7. Boucles de Contrôle Qualité (Quality Gates Automatisés)

Chaque branche dispose d'un validateur binaire (`PASS` / `FAIL`) qui empêche un défaut amont de contaminer l'aval :

1. **Audio QC (`musicamical`)** : Loudness LUFS intégré conforme à la cible ($\pm 1.0\text{ LU}$), True Peak $\le -1.0\text{ dBTP}$, absence de clipping, équilibre spectral dans le `spectral_corridors.json`.
2. **Visual QC (`T4` & `T7c`)** :
   - Score de cohérence de marque SigLIP $\ge \tau_{\text{brand}}$.
   - Inspection par VLM (Qwen2.5-VL ou ChatGPT Vision) : anatomie (mains/visages), continuité vestimentaire, texte lisible, synchronisation labiale. En cas d'échec sur `shot_014`, **seul `shot_014` est relancé** avec un seed/prompt corrigé.
3. **CAD & DFM QC (`T5B`)** :
   - Vérification géométrique OCCT : volume $> 0$, zéro face auto-intersectante, solide unique ou assemblage propre, export `.step` relu et validé par FreeCAD.
   - Vérification Impression 3D : maillage étanche (*watertight*), épaisseur de paroi $\ge e_{\min}$, simulation de tranchage (Slicer CLI) réussie sans erreur critique.
4. **Print & Tech Pack QC (`T9`)** :
   - Résolution effective $\ge 300\text{ DPI}$ à la taille d'impression finale, zéro pixel fantôme semi-transparent non voulu, présence obligatoire de tous les champs BOM/Pantone/tolérances avant compilation du PDF.

---

## 8. Roadmap de Développement Autonome pour ChatGPT (Par Vagues)

Cette feuille de route suit la logique `wave-pipeline` de `owaw`. ChatGPT doit exécuter **une vague à la fois**, écrire les tests unitaires/d'intégration associés, et valider chaque vague via `owow-doctor` avant de passer à la suivante.

### Vague 0 — Socle Monorepo, Schémas & Moteur DAG (Local CPU)
* **Objectif** : Créer la structure `owow-v2/`, importer `owaw` et `musicamical`, définir tous les JSON Schemas (`schemas/`) et coder `dag_engine.py` + `intake_router.py`.
* **Critère d'acceptation** : Un test automatisé simule (a) un départ de zéro en `T1`, (b) une reprise en `T3` avec un fichier `inputs_team/master_final.wav` verrouillé (`LOCKED_HUMAN`), et (c) une reprise en `T5B` pour un goodie. Le DAG calcule exactement les nœuds à sauter et ne modifie jamais `inputs_team/`.

### Vague 1 — Contrôleur Vast.ai RTX 3090 & Worker GPU Docker
* **Objectif** : Coder `vast_controller.py`, `gpu-worker/Dockerfile`, `worker_api.py` et `vram_manager.py` (incluant tunnel SSH, sync incrémentale et *watchdog* d'auto-extinction).
* **Critère d'acceptation** : Lancement d'un test *smoke* sur une vraie RTX 3090 Vast.ai : démarrage, exécution d'un job léger (`WhisperX` ou `FLUX` 1 image), rapatriement vérifié par SHA-256, et destruction automatique confirmée via l'API Vast.ai.

### Vague 2 — Pont Audio -> Temps (`musicamical` + `T3`) & Serveur MCP ChatGPT
* **Objectif** : Connecter `engines/audio_musicamical/` au DAG, implémenter le runner `T3` (`WhisperX` + `allin1` -> `timeline_sync.json`) et finaliser `orchestrator/mcp-bridge/server.mjs` pour ChatGPT.
* **Critère d'acceptation** : À partir d'un morceau `musicamical` ou d'un WAV humain, OWOW V2 génère automatiquement un `timeline_sync.json` valide avec beats, sections et mots alignés à la milliseconde.

### Vague 3 — Usine Visuelle 2D, Vidéo, Lip-Sync & Montage (`T4`, `T5A`, `T6`, `T7`, `T8`)
* **Objectif** : Déployer les runners GPU (`FLUX.1` + `PuLID`/`BiRefNet`, `Hunyuan3D 2.0`, `Wan 2.1/2.2` + `FramePack`, `LatentSync`, `MMAudio`, `Real-ESRGAN`/`RIFE`), le monteur déterministe `FFmpeg/OTIO` calé sur `timeline_sync.json`, et le Visual QC Gate.
* **Critère d'acceptation** : Production bout-en-bout d'un teaser musical de 20 secondes (16:9 4K + 1 Short 9:16 sous-titré) avec relance automatique d'un plan volontairement corrompu.

### Vague 4 — Usine 3D Réelle (CAD SolidWorks-Ready & Impression 3D — `T5B`)
* **Objectif** : Installer et scripter la chaîne locale CPU `CadQuery` / `build123d` / `FreeCAD Headless` / `PyMeshLab` / `PrusaSlicer CLI`. Implémenter `cad_compiler.py`, `mesh_dfm_doctor.py` et `techdraw_exporter.py`.
* **Critère d'acceptation** : Génération autonome de (1) un porte-clés paramétrique exporté en `.step`, `.iges`, `.dxf` et plan coté ISO PDF (validé à la réouverture OCCT/FreeCAD), et (2) une figurine organique convertie en `.3mf` étanche validée par Slicer CLI.

### Vague 5 — Usine Merch Textile, Mockups Blender & Tech Packs Industriels (`T9`)
* **Objectif** : Implémenter le pipeline print ($300\text{ DPI}$, vectorisation `VTracer`, mapping Pantone $\Delta E$, export broderie `.dst`), les scènes Blender mockups headless, et le générateur de Tech Packs PDF (`Typst`/`WeasyPrint`).
* **Critère d'acceptation** : À partir d'un projet clip existant, une seule commande `owow run <slug> --tracks merch_textile,goodies_cad` génère un dossier complet prêt pour fournisseur contenant les fichiers print, les fichiers `.step`/`.3mf`, les mockups 3D et le `TECHPACK_<sku>.pdf`.

---

## 9. Instruction d'Amorçage Direct pour l'Agent ChatGPT

> **Prompt système / Consigne de démarrage à transmettre à ChatGPT avec ce document :**  
> « Tu es l'architecte et le développeur autonome du projet **OWOW V2** décrit dans `OWOW_V2_WHITEPAPER.md`. Tu opères depuis mon poste local peu puissant (qui héberge `owaw` et `musicamical`) et tu pilotes à la demande une RTX 3090 (24 Go VRAM) sur Vast.ai. Respecte strictement les 5 invariants (notamment la reprise à n'importe quelle étape et la sanctuarisation de `inputs_team/`). Commence par la **Vague 0** : audite mes dossiers existants `owaw` et `musicamical`, propose le plan exact de migration vers `owow-v2/`, crée les JSON Schemas et le moteur DAG, puis exécute les tests de validation avant de passer à la Vague 1. »