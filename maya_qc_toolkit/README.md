# Geometry QC Toolkit (Maya)

Outil de quality-check pour valider une géométrie avant publish. Compatible
Maya 2022+ (PySide2) et Maya 2025+ (PySide6), aucune dépendance externe.

## Checks

| Check | Résultat |
|---|---|
| Normales verrouillées | échec si au moins une normale est verrouillée |
| Soften / Harden edges | avertissement si des arêtes dures sont présentes |
| Non-manifold geometry | échec si vertices/edges non-manifold détectés |
| Lamina faces | échec si présentes |
| UVs présentes | échec si aucune UV sur l'objet |
| UV set unique "map1" | échec si 0, 2+ UV sets, ou nom ≠ `map1` |
| Objets superposés / dupliqués | avertissement (heuristique bounding box + nb de vertices) |
| Noms de shapes uniques | échec si deux shapes partagent le même nom court |

## Installation

1. Copier le dossier `maya_qc_toolkit/` dans un répertoire présent dans
   `PYTHONPATH` / `MAYA_SCRIPT_PATH` (ex: `.../maya/scripts/`).
2. Dans Maya (Script Editor, Python) :

   ```python
   import maya_qc_toolkit
   maya_qc_toolkit.show()
   ```

3. Optionnel : glisser ce code sur une shelf pour un bouton de lancement rapide.

## Utilisation

1. Choisir la portée : sélection courante, toute la scène, ou automatique
   (sélection si non vide, sinon toute la scène).
2. Décocher les checks non pertinents si besoin.
3. "Lancer le QC" : chaque check est listé avec son statut (OK / A VERIFIER /
   ECHEC) et le détail des objets concernés.
4. Double-cliquer une ligne sélectionne les objets fautifs dans la scène.
5. Sélectionner une ligne de check avec correction automatique disponible
   (normales, arêtes, UV set, noms dupliqués) active le bouton "Corriger la
   sélection".
6. "Exporter le rapport..." écrit un `.txt` récapitulatif (utile pour
   accompagner un livrable ou une revue).

## Notes

- Le check "objets superposés" est une heuristique (bounding box + nombre de
  vertices identiques) : à confirmer visuellement, ce n'est pas un test
  d'intersection exact.
- Aucune correction automatique n'est proposée pour non-manifold / lamina
  faces / objets superposés : ces cas nécessitent une revue manuelle avant
  toute modification destructive du mesh.
- Utilisable en dehors de l'UI via `maya_qc_toolkit.qc_checks.run_checks(...)`
  (ex: script de publish, validation en batch avec `mayapy`).
