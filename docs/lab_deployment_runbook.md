# PRISM Lab-PC Deployment Runbook

**Target:** the NVGate workstation in the ZHT1 lab (Windows 11, the DAQ PC).  
**Goal:** PRISM runs continuously; every NVGate recording is auto-diagnosed within seconds of export and visible live in the browser.

---

## 1. One-time setup

### 1.1 Install Python 3.12

Download the Windows installer from python.org. During install:
- Check **"Add Python to PATH"**
- Check **"Install pip"**

Verify in PowerShell:
```
python --version    # should print Python 3.12.x
```

### 1.2 Clone the repo (or copy the folder)

If the lab PC has internet access:
```
git clone <repo-url> C:\PRISM_BEST
cd C:\PRISM_BEST
```

If not (offline PC): copy the entire `PRISM_BEST` folder to `C:\PRISM_BEST`.  
The `model/saved/` folder must be included -- the `.pt` model files are required.

### 1.3 Create a virtual environment and install dependencies

Open PowerShell in `C:\PRISM_BEST`:

```powershell
python -m venv .venv
.venv\Scripts\Activate.ps1        # (or activate.bat in cmd)
pip install --upgrade pip
pip install -r requirements.txt
```

If pip fails on `torch` (large download / no internet): download the CPU-only wheel
from pytorch.org and install locally:
```
pip install torch-<version>-cp312-cp312-win_amd64.whl
pip install -r requirements.txt
```

### 1.4 Configure paths

Edit `config/config.yaml` -- the only file you need to touch for a basic lab install.

Set `incoming_dir` to wherever PRISM should watch for new recordings (see section 2):
```yaml
paths:
  incoming_dir: data/zht1_incoming   # default; change to NVGate export folder for Path A
api:
  host: "127.0.0.1"   # keep for local-only; set "0.0.0.0" for LAN access
  port: 8000
```

If you want other lab PCs (e.g. a laptop) to see the dashboard over the local network,
set `host: "0.0.0.0"` and open port 8000 in Windows Defender Firewall.

### 1.5 (Optional) Connect to Supabase for cloud persistence

Create a `.env` file in the repo root (NEVER commit this file):

```
PRISM_STORAGE_BACKEND=postgres
SUPABASE_DB_URL=postgresql://postgres.<ref>:<password>@aws-1-ap-southeast-1.pooler.supabase.com:5432/postgres
GROQ_API_KEY=<your-groq-key>
PRISM_AUTH_SECRET=<64-hex-string>
```

Use the **SESSION POOLER** URL (the `pooler.supabase.com` host), NOT the direct
`db.<ref>.supabase.co` host -- the direct host is IPv6-only and will not resolve on a
standard lab IPv4 network.

Without `.env`, PRISM stores diagnoses locally in `data/prism.db` (SQLite, zero-config,
fully offline).

---

## 2. DAQ integration: getting recordings into PRISM

Three paths -- choose whichever fits your NVGate setup.

---

### Path A -- Point incoming_dir at NVGate's export folder (simplest)

**Requires:** NVGate can auto-export and its filename template supports including RPM.

1. In NVGate: configure the auto-export destination folder (e.g. `C:\NVGate\exports`).
2. Configure the filename template to include the shaft RPM.  
   NVGate typically allows a "comment" or "note" field in the Measurement Setup that
   becomes part of the filename. Put the speed there in the form `_NNNNrpm_`.  
   Example result: `20260620_143012_1500rpm_bearing_test.txt`

3. Point `incoming_dir` at that folder in `config/config.yaml`:
   ```yaml
   paths:
     incoming_dir: "C:/NVGate/exports"
   ```

4. Start PRISM (section 3). Every new NVGate export is diagnosed automatically.

**Filename RPM rule** (single source: `ingestion/manifest.py:rpm_from_filename`):

The filename must contain `_NNNNr_` or `_NNNNrpm_` (3-4 digits, case-insensitive):
```
_300r_    _1500rpm_    _2002RPM.    <- valid
_300Hz_   _speed1500_              <- NOT matched -> file refused
```
A refused file gets a `.processed` sidecar with `refused: no rpm ...` and is not
retried. Rename the file (add `_NNNNrpm_`) and drop it in the folder again.

---

### Path B -- NVGate bridge (exports to its own folder; no RPM in name)

**Use when:** NVGate's filename template cannot include RPM, OR its export folder cannot
be `incoming_dir` directly (e.g. NVGate needs to write to its own project folder).

The bridge watches NVGate's export folder, waits for each file to finish writing, stamps
the RPM into the name, and copies it to PRISM's `incoming_dir`.

1. Configure `config.yaml`:
   ```yaml
   daq:
     nvgate_export_dir: "C:/NVGate/exports"   # where NVGate writes
     default_rpm: 1500                         # shaft speed for this session
     file_stable_wait_s: 2.0                   # seconds after last write before moving
   paths:
     incoming_dir: data/zht1_incoming          # PRISM's watched folder (default)
   ```

2. In a second PowerShell window (alongside PRISM), run the bridge:
   ```powershell
   cd C:\PRISM_BEST
   .venv\Scripts\Activate.ps1
   python -m deploy.nvgate_bridge
   ```
   Or override config at the command line:
   ```
   python -m deploy.nvgate_bridge --source "C:/NVGate/exports" --rpm 1500
   ```
   **Change `--rpm` whenever you change the rotor speed.**

3. Single-scan test (no PRISM running needed):
   ```
   python -m deploy.nvgate_bridge --source "C:/NVGate/exports" --rpm 1500 --once
   ```

The bridge copies each source file (the original stays in NVGate's folder). If the
filename already contains `_NNNNrpm_`, the bridge keeps the name as-is. If not, it
prepends `_NNNNrpm` to the stem: `meas_001.txt` -> `meas_001_1500rpm.txt`.

---

### Path C -- Manual upload via the web UI

No automation. After each measurement:

1. Open http://127.0.0.1:8000 -> **Workbench**
2. Choose the exported `.txt`, enter the shaft RPM, click **Run diagnosis**

Results appear immediately. This path ignores `incoming_dir` entirely and is useful
for single ad-hoc recordings or when evaluating a recording offline.

---

### Path D -- Digital twin (switchable source)

PRISM consumes ONE input source at a time. The Dashboard has a **SOURCE** toggle
(`NVGate Rig` / `Digital Twin`) that hard-switches which folder the watcher reads --
the diagnosis pipeline is identical for both.

1. Configure both sources in `config/config.yaml` (defaults shown):
   ```yaml
   sources:
     active: nvgate                        # source used at startup
     nvgate: {dir: data/zht1_incoming}     # real rig (NVGate / bridge drop)
     twin:   {dir: data/twin_incoming}     # the twin device writes OROS .txt here
   ```
2. The twin (on its own device) must write **OROS `.txt`** files -- all four channels
   (acc, vel, dis1, dis2) at `source.source_fs`, with the shaft RPM in the filename
   (`_NNNNrpm_`) -- into the twin folder, via a shared/mounted folder (recommended) or
   by POSTing to `/upload`.
3. On the Dashboard, click **Digital Twin** to switch. PRISM stops consuming NVGate
   files and processes only NEW twin readings (pre-existing files are baseline-marked
   so the feed is not flooded). Click **NVGate Rig** to switch back.

The live choice is mirrored to `data/active_source.txt`, so a restart resumes the last
selection. `GET /health` and `GET /api/source` report the active source.

---

## 3. Starting PRISM

### Option 1 -- batch script (quickest)

```
cd C:\PRISM_BEST
deploy\start_prism.cmd
```

Leave the window open. Open http://127.0.0.1:8000 in a browser.

### Option 2 -- PowerShell

```powershell
cd C:\PRISM_BEST
.venv\Scripts\Activate.ps1
python -m api.main
```

### Option 3 -- Windows Task Scheduler (auto-start on login, recommended for lab)

1. Open **Task Scheduler** -> **Create Basic Task**
2. Trigger: "When I log on" (or "When the computer starts")
3. Action: Start a program
   - Program: `C:\PRISM_BEST\.venv\Scripts\python.exe`
   - Arguments: `-m api.main`
   - Start in: `C:\PRISM_BEST`
4. In the task's **Settings** tab, check "If the task fails, restart every 1 minute"
   (up to 3 attempts) so PRISM recovers from a crash automatically.
5. To also auto-start the bridge (Path B): create a second task with  
   Arguments: `-m deploy.nvgate_bridge`

If the lab PC is administered (Group Policy blocks Task Scheduler), use NSSM
(Non-Sucking Service Manager) to register PRISM as a Windows service instead.

---

## 4. Smoke test

1. Start PRISM: `deploy\start_prism.cmd`
2. Open http://127.0.0.1:8000 -- the site should load.
3. Check http://127.0.0.1:8000/health:
   ```json
   {"status":"ok","storage_backend":"sqlite","model_stage":"transferred"}
   ```
4. Drop a real OROS `.txt` export into `incoming_dir` (Path A/B), or upload via Workbench (Path C).
5. Within a few seconds the Dashboard live feed shows the new diagnosis; History stores it.

**If the watcher is not firing:**
- Console should print `[watcher] watching ... (interval 5s)` at startup.
- On a new file: `[watcher] processing <filename>` -> `[watcher] done`.
- If it prints `refused: no rpm ...`, the filename lacks the speed token -- rename it.

---

## 5. Open items (confirm with mentor)

| Item | Question |
|------|---------|
| NVGate auto-export | Does the license include scheduled/automatic export after each measurement? (NVDrive? built-in auto-save?) |
| Filename template | Can NVGate include `_NNNNrpm_` in the exported name? |
| Export folder | What folder does NVGate write to? Local drive or network share? |
| Lab PC admin rights | Is Python install / Task Scheduler accessible, or managed by IT? |
| LAN access | Should the dashboard be visible from other lab PCs? (set `host: "0.0.0.0"`) |
| Bearing serial | Confirm serial number of the mounted SKF 6203 for the manifest. |
