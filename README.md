# Passerelle · fracture numérique TTA

Atlas interactif de la fracture numérique dans les 146 communes de Tanger-Tétouan-Al Hoceïma : carte des scores, fiche par commune, types de communes, blocs de communes fragiles, simulateur de centres de proximité et méthode.

Site 100 % statique : `index.html` + `data/*.json`. Aucune compilation.

## Lancer en local

```
python3 -m http.server 8000
```

Puis ouvrir http://localhost:8000.

## Publier sur GitHub Pages

Settings → Pages → Source : « Deploy from a branch » → `main` / `(root)` → Save.
Le site est en ligne quelques minutes plus tard à `https://<utilisateur>.github.io/<dépôt>/`.

## Données

Construites à partir du recensement 2024 du HCP, d'Ookla, d'OpenStreetMap et de WorldPop. Voir la branche data-pipeline.
