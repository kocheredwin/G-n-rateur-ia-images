# Studio K2

Générateur d'images par IA **100 % local** pour Windows : une vraie fenêtre (pas de navigateur), génération rapide en mode *Brouillon* ou *Qualité*, retouche au pinceau, agrandissement de l'image, galerie, et un **atelier d'entraînement de LoRA** (visage, objet, style, concept). Rien ne quitte ton ordinateur.

Modèle visé par défaut : `krea/Krea-2-Turbo` (réglable dans ⚙ Réglages).

## Utiliser le .exe

1. Télécharge `StudioK2.exe` (onglet **Actions** du dépôt, dernière exécution « Compiler StudioK2.exe », artefact `StudioK2-windows`).
2. Double-clique. Au **premier lancement** une fenêtre prépare tout (Python isolé, PyTorch CUDA, moteur d'images : plusieurs Go, quelques minutes). Les lancements suivants sont immédiats.
3. Ouvre ⚙ **Réglages** : vérifie le modèle, le profil mémoire (détecté automatiquement) et enregistre. Le modèle se télécharge à la première génération.

Les données (images, LoRA, réglages) sont dans `%LOCALAPPDATA%\StudioK2`. Options du lanceur : `--demo` (sans moteur IA), `--reinstall` (refaire l'installation du moteur).

Prérequis : Windows 10/11 64 bits, carte NVIDIA récente (24 Go de VRAM conseillés), pilote à jour, [WebView2](https://developer.microsoft.com/microsoft-edge/webview2/) (déjà présent sur Windows 11).

## Fonctions

| | |
|---|---|
| **Créer** | prompt + Entrée, Brouillon (rapide, taille réduite) / Qualité, formats, 1 à 4 images, LoRA avec poids, seed / étapes / guidance, « Finaliser » un brouillon à l'identique |
| **Retoucher** | pinceau (inpainting : le reste de l'image reste identique au pixel près), agrandir vers un nouveau format (outpainting), upscale ×2 / ×4 |
| **Galerie** | recherche, favoris, import, export PNG (le prompt et les réglages sont dans le fichier) |
| **LoRA** | assistant en 5 étapes : Quoi → Images → Légendes → Réglages → Entraîner, avec préréglages selon le type et la mémoire, courbe de perte et aperçus |
| **Réglages** | modèle, profil mémoire (8 / 12 / 16 / 24 / 32 Go), moteur, entraînement |

## État réel : ce qui est testé et ce qui ne l'est pas

- ✅ Testé automatiquement (`pytest`, 20 tests) et en navigateur : l'API, la file d'attente, la galerie, la retouche, l'agrandissement, tout l'atelier LoRA, le lanceur (étapes, empreintes, copie de l'application), avec un **moteur de démonstration** (illustrations synthétiques, pas de l'IA).
- ⚠️ **Jamais exécuté sur un GPU** : le moteur réel (`studio_k2/engines/diffusers_engine.py`), la quantification, le chargement de `krea/Krea-2-Turbo` et les valeurs par défaut (étapes, guidance) sont écrits d'après la documentation de `diffusers`, sans avoir pu être essayés. Il faudra probablement les ajuster à la fiche exacte du modèle.
- ⚠️ **Entraînement de LoRA réel** : piloté via [ai-toolkit](https://github.com/ostris/ai-toolkit) (à installer, dossier à renseigner dans Réglages) ou via une commande personnalisée. La configuration générée est à valider pour ce modèle (`trainer.arch`, `trainer.extra` dans `config.json`). Sans cela, seule la simulation (LoRA marquées « démo ») fonctionne.
- ⚠️ Le lanceur Windows (installation automatique) est compilé par GitHub Actions ; son comportement complet n'a pas pu être essayé sous Windows.
- Les LoRA « démo » ne peuvent pas être utilisées avec le vrai moteur.

## Développer

```bash
pip install -r requirements.txt pytest httpx
STUDIO_K2_ENGINE=mock python -m studio_k2 --browser   # interface dans le navigateur, moteur de démo
python -m pytest -q tests
```

- `studio_k2/app.py` API FastAPI · `jobs.py` file d'attente · `engines/` moteurs (démo, diffusers) · `lora/` atelier LoRA · `web/` interface · `desktop.py` fenêtre native
- `launcher/launcher.py` lanceur compilé en `.exe` par `.github/workflows/build-exe.yml`
- `design/maquettes-interface.html` : les 5 maquettes d'interface comparées (l'« Atelier » a été retenu)

## Modèles, disque d'installation et petites cartes (6 Go)

- **Choix du modèle** (onglet Créer, panneau de droite) : **Krea 2** (par défaut, Turbo : 8 étapes, sans CFG) ou **SDXL rapide** (SDXL Turbo, 1 à 4 étapes, tient dans 6 Go). Le changement recopie les bons réglages (étapes, guidance, précision, taille). Une LoRA est liée au modèle sur lequel elle a été entraînée : les autres sont grisées.
- **LoRA Krea 2** : conformément à la recommandation officielle de Krea, l'entraînement se fait sur **Krea-2-Raw** et la LoRA s'applique ensuite sur **Turbo**.
- **Choix du disque** : au premier lancement, StudioK2.exe affiche les disques et leur espace libre, conseille celui qui a le plus de place (en évitant C: s'il y en a un autre) et mémorise le choix. Moteur, cache des modèles Hugging Face (`models/`), cache de `uv` et fichiers temporaires restent dans le dossier choisi. Pour recommencer : `StudioK2.exe --choose-location` (ou `--install-dir D:\StudioK2`).
- **Profil 6 Go** (détecté automatiquement) : décharge vers la RAM, Krea 2 en 4 bits. Fonctionne en principe grâce aux 64 Go de RAM, mais très lent ; SDXL rapide est le choix confortable sur une RTX 2060. Ferme les autres programmes qui utilisent la carte (DaVinci Resolve, Chrome) pendant la génération. **Non testé sur une vraie carte.**

### Autres moteurs rapides repérés (recherche web, non intégrés)
| Piste | Intérêt | Limites |
|---|---|---|
| FLUX.2 [klein] 4B (Apache 2.0) | 4 étapes, génération en environ 1 s sur carte récente | ~13 Go de VRAM officiels sans quantification ; LoRA : 12 à 24 Go |
| Z-Image-Turbo (6B, Apache 2.0) | 8 étapes, la plus citée pour les cartes 6 à 8 Go (quantifiée) | fp16 sur RTX 20xx non confirmé |
| SDXL Lightning / Hyper-SD / DMD2 | 1 à 4 étapes, LoRA SDXL nombreuses | qualité 1 étape inégale ; Hyper-SD ressort le mieux à 1 étape |
| stable-diffusion.cpp (GGUF) | CUDA, **Vulkan** (AMD/Intel), Metal, SYCL : la seule piste « toutes cartes » | autre moteur (C++), à intégrer séparément |
| Nunchaku / SVDQuant | FLUX 4 bits, 2 à 3× plus rapide, ~4 Go avec décharge | NVIDIA uniquement |
| SANA 0.6B | très rapide | licence non commerciale |
