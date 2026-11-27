# The Mage – personaggio giocabile riggato (RPG)

Modello 3D stilizzato generato in modo procedurale con Blender (`bpy`) a partire dal concept sheet.

| File | Uso |
|---|---|
| `export/mage.glb` | Godot / Three.js / Unity (glTF) – mesh, scheletro, texture e animazioni |
| `export/mage.fbx` | Unity / Unreal |
| `export/mage.blend` | Sorgente Blender (animazioni nelle tracce NLA) |
| `build_mage.py` | Script che rigenera tutto: `python build_mage.py` (richiede `pip install bpy numpy`) |

- **~39k triangoli**, altezza 1,76 m, A-pose, guarda verso -Y in Blender (+Z avanti in glTF).
- **Parti modulari** (mesh separate, stesso scheletro): `Body`, `Hair`, `Tunic`, `Pants`, `Boots`, `Gloves`, `Belts`, `Cape`, `Staff`.
- **Scheletro, 49 ossa**: `Root > Hips > Spine > Chest > Neck > Head`, braccia (`Shoulder/UpperArm/LowerArm/Hand` + 5 dita x 2 falangi), gambe (`UpperLeg/LowerLeg/Foot/Toes`), `Cape1-3`, `Ponytail`, `Staff`, socket `Weapon.L/R` nel palmo.
- **Animazioni di prova**: `Idle` (0-60), `Walk` (0-32), `Run` (0-20), `Cast` (0-45), 30 fps, loop per le prime tre.
- Il bastone sta sulla schiena con un osso suo (`Staff`, figlio di `Chest`): per impugnarlo basta rifarlo figlio di `Weapon.R`.
- Cristallo con materiale emissivo (aggiungere bloom nel motore).
