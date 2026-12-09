# Board STEP files

Two STEP files of the assembled board live in `mechanical/`:

| File | What it is | Use it for |
|---|---|---|
| `<project>_<rev>.step` | KiCad's export: an assembly with one component per part | Exact reference, other ECAD/MCAD tools |
| `<project>_<rev>_light.step` | Made from the export by `lighten_step.py`: one part, touching solids fused into one body, every face colour kept | Opening in Fusion 360 / SolidWorks without lag (housing design) |

Both are generated and ignored by git; attach them to the GitHub release of each revision.
In the commands below, replace `<project>_<rev>` (e.g. `MyBoard_v1_0`) and `template.kicad_pcb`
with your project's names.
All commands below run in **PowerShell from this folder** (`mechanical/scripts`).

## 1. Set up the Python environment (once)

Needs Python 3.10 or newer (`python --version`). Installs the OpenCASCADE bindings
(`cadquery-ocp`, about 100 MB download) into `.venv` here; `.venv` is ignored by git.

```powershell
python -m venv .venv
```

```powershell
.venv\Scripts\python -m pip install --upgrade cadquery-ocp
```

Check:

```powershell
.venv\Scripts\python -c "import OCP; print('OCP', OCP.__version__)"
```

To start again, delete the `.venv` folder and repeat.

## 2. Export the board STEP from KiCad

```powershell
& "C:\Program Files\KiCad\10.0\bin\kicad-cli.exe" pcb export step --force -o ..\<project>_<rev>.step ..\..\pcb\template.kicad_pcb
```

This gives the board body and all component models, which is enough for housing work. For a
fuller look add `--include-tracks --include-pads --include-zones --include-silkscreen`; the
files get several times larger. Save the board in KiCad first: the export reads the file on
disk. The same export is in the KiCad PCB editor under File > Export > STEP.

## 3. Make the light STEP

```powershell
.venv\Scripts\python lighten_step.py ..\<project>_<rev>.step ..\<project>_<rev>_light.step
```

Takes under a minute. It prints how many solids went in and came out and how many faces kept
their colour. Options:

- `--fuzzy 0.001`: tolerance in mm for treating solids as touching (default 0.001).
- `--no-fuse`: only flatten to one part, don't fuse (more bodies, faster).
- `--name PCB`: name of the part in the output.

## Files

| File | Purpose |
|---|---|
| `lighten_step.py` | Flatten, fuse and write the light STEP |
| `stepload.py` | Reads a STEP assembly with its colours (used by `lighten_step.py`) |
