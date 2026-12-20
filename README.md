# Passerelle · fracture numérique au Maroc

Atlas interactif de la fracture numérique au Maroc, du niveau régional au niveau communal :
12 régions, 75 provinces et 1 538 communes (découpage du recensement 2024).

- **Carte** à trois échelles (régions, provinces, communes), avec le score global ou l'un des 4 axes.
- **Fiches** de chaque territoire : score, détail des indicateurs, rang, comparaison.
- **Types de communes** (4 profils) et **blocs** de communes fragiles voisines.
- **Simulateur** de centres de proximité (Tanger-Tétouan-Al Hoceïma pour l'instant).

Site 100 % statique : `index.html` + `data/`. Aucune compilation.

## Données et calculs

La branche [`data-pipeline`](https://github.com/milyasse/passerelle-tta/tree/data-pipeline) contient la chaîne de calcul
(Python, exécutée par GitHub Actions) :

| Étape | Script | Source |
|---|---|---|
| Tables communales du recensement | `pipeline/fetch_rgph.py` | Plateforme des résultats du RGPH 2024 (HCP) |
| Contours | `pipeline/fetch_osm_admin.sh` puis `pipeline/build_ref.py` | OpenStreetMap, rattaché aux codes officiels |
| Débits Internet | `pipeline/fetch_ookla.py` | Ookla open data 2024 |
| Score, types, blocs | `pipeline/build_score.py` | — |
| Fichiers du site | `pipeline/build_site.py` | — |

Méthode inspirée du projet Tizi (https://digitalscore.lsi2.workers.dev/methode).

## Lancer en local

```
python3 -m http.server 8000
```
