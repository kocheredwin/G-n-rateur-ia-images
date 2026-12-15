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
