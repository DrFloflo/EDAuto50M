# EDAuto50M

Double-clique sur **Lancer.cmd** pour ouvrir la petite fenêtre de contrôle. Clique sur **Démarrer**, puis passe sur Elite Dangerous dans les services de spatioport. Laisse la souris libre pendant la recherche. La fenêtre indique l'état de la recherche et le temps restant avant le prochain passage. **F8** ou le bouton **Arrêter** interrompt la surveillance en gardant la fenêtre ouverte.

Le premier passage démarre après deux secondes au premier plan. Le script ouvre le tableau de missions, choisit Tous et parcourt la liste à la molette. Il ouvre une fiche minière uniquement si la liste indique exactement 50 000 000 CR. Il ignore les montants illisibles. La fiche doit confirmer le montant exact de la récompense financière et l'un des minerais suivants.

| Français | Anglais |
| --- | --- |
| Or | Gold |
| Argent | Silver |
| Bertrandite | Bertrandite |
| Gallite | Gallite |
| Indite | Indite |

À la première correspondance, trois bips retentissent, une capture est enregistrée dans `detections` et la recherche s'arrête sur la fiche. Accepte ou refuse toi-même la mission et clique à nouveau sur **Démarrer** depuis les services pour reprendre. Aucune acceptation automatique.

Le chrono démarre dès le début de la recherche. Si la recherche ne donne rien, laisse le jeu au sélecteur « Sélectionner tableau de missions » ou aux services de spatioport. Le programme repart automatiquement de ces deux écrans **610 secondes après le début du passage précédent**. Si le jeu est en arrière-plan à cette échéance, il attend son retour. Si le jeu perd le focus pendant la navigation ou qu'un écran inattendu apparaît, le programme s'arrête.

## Configuration et limites

- Windows, jeu en 16:9, interface et couleurs d'origine comme sur les captures. Privilégier 2560 × 1440 en mode sans bordure avec le curseur du jeu activé.
- Conserver les sept PNG du dossier `screens` avec leurs noms. Les icônes de référence sont extraites de ces fichiers au démarrage.
- L'OCR Windows fonctionne localement. Un mauvais contraste, un changement de mise en page, une autre échelle ou une lecture erronée peuvent faire manquer une offre. Vérifie la fiche avant de l'accepter.
- Tests sur captures françaises et exemples synthétiques bilingues. Le parcours en jeu et la disposition anglaise restent à valider.

## Réinstallation et tests

L'environnement Python 3.13 du projet est déjà équipé. Pour le recréer si nécessaire, depuis PowerShell dans ce dossier :

```powershell
py -3.13 -m venv .venv
.\.venv\Scripts\python.exe -m pip install -r app\requirements.txt
```

Pour tester sans contrôler le jeu, exécuter `.\.venv\Scripts\python.exe -m unittest -v`.
