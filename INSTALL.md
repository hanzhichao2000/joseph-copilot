# Install, upgrade and rollback

Use Python 3.11 or newer, Git, a working `venv` and pip, and network access to
the public repository and its dependencies. Check `python3 --version` and
`git --version` on macOS/Linux, or `py -3 --version` and `git --version` in
PowerShell. If a prerequisite is missing, install it using your operating
system's instructions and stop until those commands work. No administrator or
global Python installation is needed for the steps below.

Read this guide from the latest public repository: release v0.1.4 predates
this guide and does not contain it. The default below installs that stable
release and its bundled Skills, pinned to its full Git commit. Newer guide or
Skill features are not implied for that older release.
For a different revision, replace the entire 40-character commit with the
intended full commit in both platform blocks. Verify its origin and record it:
package version alone does not distinguish different commits. Dependencies are
resolved by pip; this is not a lock of their entire dependency graph.

Pick a new absolute directory for each attempt, including retries. Do not move a
venv after creation. These examples use `copilot installs` under your home;
replace the whole path as needed, keeping the quotes. Run each command in order
and stop on any error. The directory creation deliberately fails if it already
exists, so a repeat cannot overwrite an existing installation.

## Create a candidate

macOS or Linux (shell):

```sh
export COPILOT_COMMIT=ce0f11566b51f4c4e439d0533236dd1a175356ec
export COPILOT_SLOT="$HOME/copilot installs/v0.1.4-first"
export COPILOT_PY="$COPILOT_SLOT/venv/bin/python"
(
set -e
mkdir -p "$(dirname "$COPILOT_SLOT")"
mkdir "$COPILOT_SLOT"
python3 -I -X utf8 -m venv "$COPILOT_SLOT/venv"
PIP_CONFIG_FILE=/dev/null "$COPILOT_PY" -I -X utf8 -m pip --isolated install "git+https://github.com/hanzhichao2000/joseph-copilot.git@$COPILOT_COMMIT"
)
```

Windows PowerShell:

```powershell
& {
$ErrorActionPreference = 'Stop'
$env:COPILOT_COMMIT = 'ce0f11566b51f4c4e439d0533236dd1a175356ec'
$env:COPILOT_SLOT = Join-Path $HOME 'copilot installs/v0.1.4-first'
New-Item -ItemType Directory -Force -Path (Split-Path -Parent $env:COPILOT_SLOT) -ErrorAction Stop | Out-Null
New-Item -ItemType Directory -Path $env:COPILOT_SLOT -ErrorAction Stop | Out-Null
py -3 -I -X utf8 -m venv "$env:COPILOT_SLOT/venv"
if ($LASTEXITCODE -ne 0) { throw 'Environment creation failed' }
$env:COPILOT_PY = Join-Path $env:COPILOT_SLOT 'venv/Scripts/python.exe'
$previousPipConfig = [Environment]::GetEnvironmentVariable('PIP_CONFIG_FILE', 'Process')
try {
    $env:PIP_CONFIG_FILE = & $env:COPILOT_PY -I -X utf8 -c 'import os; print(os.devnull)'
    if ($LASTEXITCODE -ne 0) { throw 'Cannot locate null device' }
    & $env:COPILOT_PY -I -X utf8 -m pip --isolated install "git+https://github.com/hanzhichao2000/joseph-copilot.git@$env:COPILOT_COMMIT"
    if ($LASTEXITCODE -ne 0) { throw 'Installation failed' }
} finally {
    [Environment]::SetEnvironmentVariable('PIP_CONFIG_FILE', $previousPipConfig, 'Process')
}
}
```

PowerShell does not automatically stop on native command failures: check
`$LASTEXITCODE` after every Python command below and stop if it is nonzero.
The pip command ignores pip environment options and configuration files; it
installs into the new venv. Never reuse a failed candidate directory; choose a new one after fixing the
cause. Do not activate the environment or use an unqualified `pip` or CLI.

### If the package index is unreachable

`--isolated` ignores pip configuration files, so pip contacts `pypi.org`
directly. If that index is blocked (common in mainland China), dependency
resolution fails with `No matching distribution found` for a dependency such
as `pydantic`. Keep `--isolated` and add an explicit mirror to the same
command; Git clones of the public repositories still use GitHub.

Replace only the `pip ... install` step in the candidate commands above.

macOS or Linux:

```sh
PIP_CONFIG_FILE=/dev/null "$COPILOT_PY" -I -X utf8 -m pip --isolated install \
    --index-url https://pypi.tuna.tsinghua.edu.cn/simple \
    "git+https://github.com/hanzhichao2000/joseph-copilot.git@$COPILOT_COMMIT"
```

Windows PowerShell (inside the same block, keeping the `PIP_CONFIG_FILE` and
`$LASTEXITCODE` handling):

```powershell
& $env:COPILOT_PY -I -X utf8 -m pip --isolated install `
    --index-url https://pypi.tuna.tsinghua.edu.cn/simple `
    "git+https://github.com/hanzhichao2000/joseph-copilot.git@$env:COPILOT_COMMIT"
```

`https://mirror.sjtu.edu.cn/pypi/web/simple` is an alternative mirror. The
first install resolves the pinned Joseph dependencies from several Git
repositories (about eight at v0.1.4) and can take several minutes (roughly
4–5 minutes on a typical connection). If it fails, keep the failed directory
and retry from a new candidate slot.

## Verify the candidate

Run the following commands in order. The verification program checks the
installed distribution's Git source and commit, prints the interpreter and
Skill location, and checks all bundled Skill files. Stop on any error. The
`receipt.json` file is written last, only after every check and the demo pass.

macOS or Linux:

```sh
(
set -e
"$COPILOT_PY" -I -X utf8 - <<'PYVERIFY'
import importlib.metadata as metadata
import json
import os
from pathlib import Path
import sys

package = metadata.distribution("joseph-copilot")
source = json.loads(package.read_text("direct_url.json"))
assert source["url"] == "https://github.com/hanzhichao2000/joseph-copilot.git"
assert source["vcs_info"]["commit_id"] == os.environ["COPILOT_COMMIT"]
skills = Path(sys.prefix) / "share/joseph-copilot/skills"
for name in ("SKILL.md", "data.md", "evaluation.md", "lesson.md"):
    assert (skills / "joseph-copilot" / name).is_file()
assert (skills / "joseph-robustness/SKILL.md").is_file()
print("python:", sys.executable, "version:", package.version)
print("commit:", source["vcs_info"]["commit_id"], "skills:", skills)
PYVERIFY
"$COPILOT_PY" -I -X utf8 -m joseph_copilot.copilot doctor > "$COPILOT_SLOT/doctor.json"
"$COPILOT_PY" -I -X utf8 -c 'import json,os,pathlib; p=pathlib.Path(os.environ["COPILOT_SLOT"]); d=json.loads((p/"doctor.json").read_text(encoding="utf-8")); assert d["free_path"] is True; print("free_path:", d["free_path"])'
"$COPILOT_PY" -I -X utf8 -m joseph_copilot.copilot evaluate --demo --output "$COPILOT_SLOT/demo"
"$COPILOT_PY" -I -X utf8 - <<'PYRECEIPT'
import importlib.metadata as metadata
import json
import os
from pathlib import Path
import sys

slot = Path(os.environ["COPILOT_SLOT"])
demo = slot / "demo"
run = json.loads((demo / "run.json").read_text(encoding="utf-8"))
assert all((demo / name).is_file() for name in ("report.html", "metrics.csv", "run.json"))
assert run["synthetic"] is True
doctor = json.loads((slot / "doctor.json").read_text(encoding="utf-8"))
assert doctor["free_path"] is True
package = metadata.distribution("joseph-copilot")
source = json.loads(package.read_text("direct_url.json"))
receipt = {
    "python": sys.executable,
    "version": package.version,
    "commit": source["vcs_info"]["commit_id"],
    "skills": str(Path(sys.prefix) / "share/joseph-copilot/skills"),
    "doctor": str(slot / "doctor.json"),
    "demo": str(demo),
    "synthetic": run["synthetic"],
}
(slot / "receipt.json").write_text(
    json.dumps(receipt, indent=2) + "\n", encoding="utf-8")
print("synthetic:", run["synthetic"])
print("receipt:", slot / "receipt.json")
PYRECEIPT
)
```

Windows PowerShell:

```powershell
& {
$ErrorActionPreference = 'Stop'
@'
import importlib.metadata as metadata
import json
import os
from pathlib import Path
import sys

package = metadata.distribution("joseph-copilot")
source = json.loads(package.read_text("direct_url.json"))
assert source["url"] == "https://github.com/hanzhichao2000/joseph-copilot.git"
assert source["vcs_info"]["commit_id"] == os.environ["COPILOT_COMMIT"]
skills = Path(sys.prefix) / "share/joseph-copilot/skills"
for name in ("SKILL.md", "data.md", "evaluation.md", "lesson.md"):
    assert (skills / "joseph-copilot" / name).is_file()
assert (skills / "joseph-robustness/SKILL.md").is_file()
print("python:", sys.executable, "version:", package.version)
print("commit:", source["vcs_info"]["commit_id"], "skills:", skills)
'@ | & $env:COPILOT_PY -I -X utf8 -
if ($LASTEXITCODE -ne 0) { throw 'Source verification failed' }
@'
import json
import os
from pathlib import Path
import subprocess
import sys

result = subprocess.run([sys.executable, "-I", "-X", "utf8", "-m",
                         "joseph_copilot.copilot", "doctor"],
                        check=True, stdout=subprocess.PIPE)
report = json.loads(result.stdout)
assert report["free_path"] is True
(Path(os.environ["COPILOT_SLOT"]) / "doctor.json").write_bytes(result.stdout)
print("free_path:", report["free_path"])
'@ | & $env:COPILOT_PY -I -X utf8 -
if ($LASTEXITCODE -ne 0) { throw 'Doctor failed or free path unavailable' }
& $env:COPILOT_PY -I -X utf8 -m joseph_copilot.copilot evaluate --demo --output "$env:COPILOT_SLOT/demo"
if ($LASTEXITCODE -ne 0) { throw 'Demo failed' }
foreach ($name in @('report.html', 'metrics.csv', 'run.json')) {
    if (-not (Test-Path -PathType Leaf -LiteralPath "$env:COPILOT_SLOT/demo/$name")) { throw "Missing $name" }
}
$demo = Get-Content -Raw -LiteralPath "$env:COPILOT_SLOT/demo/run.json" -Encoding UTF8 | ConvertFrom-Json
if ($demo.synthetic -ne $true) { throw 'Demo report is not synthetic' }
@'
import importlib.metadata as metadata
import json
import os
from pathlib import Path
import sys

slot = Path(os.environ["COPILOT_SLOT"])
demo = slot / "demo"
run = json.loads((demo / "run.json").read_text(encoding="utf-8"))
assert all((demo / name).is_file() for name in ("report.html", "metrics.csv", "run.json"))
assert run["synthetic"] is True
doctor = json.loads((slot / "doctor.json").read_text(encoding="utf-8"))
assert doctor["free_path"] is True
package = metadata.distribution("joseph-copilot")
source = json.loads(package.read_text("direct_url.json"))
receipt = {
    "python": sys.executable,
    "version": package.version,
    "commit": source["vcs_info"]["commit_id"],
    "skills": str(Path(sys.prefix) / "share/joseph-copilot/skills"),
    "doctor": str(slot / "doctor.json"),
    "demo": str(demo),
    "synthetic": run["synthetic"],
}
(slot / "receipt.json").write_text(
    json.dumps(receipt, indent=2) + "\n", encoding="utf-8")
print("receipt:", slot / "receipt.json")
'@ | & $env:COPILOT_PY -I -X utf8 -
if ($LASTEXITCODE -ne 0) { throw 'Receipt was not written' }
}
```

Inspect `demo/report.html`, `demo/metrics.csv`, and `demo/run.json`
under the candidate directory; all must exist and the run must be synthetic.
`receipt.json` appears only after these checks pass. These are test outputs, not
research results. If any check fails, stop and keep the previous environment, its
Skills and all research files unchanged.

## Use and switch

Record the verified interpreter path, commit, Skill directory and demo result
as one candidate; after every check passes, the verification step writes them
to `receipt.json` in the candidate slot, including the `doctor.json` and demo
paths plus the demo's `synthetic` flag. Use that absolute interpreter with
`-I -X utf8 -m joseph_copilot.copilot` for CLI calls. Point your host at the printed Skill directory from the same
candidate, using its existing Skill installation or discovery mechanism if it
supports selecting a local directory. Include the four primary files together;
include `joseph-robustness` when needed for its crosslinks. Verify the host
loads the selected files in a fresh session. Before running any Skill command,
verify that its selected Skill source and the recorded interpreter have the
same full commit. Treat bare `joseph-copilot` commands in older Skills as
shorthand and invoke them with the recorded interpreter instead. Hosts differ: if yours cannot
register a selected local directory, read the files directly or follow its
own local installation instructions; this guide cannot promise discovery.
Never overwrite an existing Skill directory or user edits. If copying is
necessary, copy into a new host-supported location and compare the four files
with the candidate before selecting it. If the host requires a fixed existing
location, preserve it and its edits and use the host's documented safe switch;
if no safe switch exists, keep using the old installation.

For a host that explicitly supports project-local `.agents/skills`, the
following macOS/Linux example prepares the primary Skill in the current
research project. Run it only after verification and only when that project
location is supported by the host. It fails if the destination already exists;
keep any existing directory and edits. This prepares files, not host discovery.

```sh
export COPILOT_PROJECT="$PWD"
(
set -e
"$COPILOT_PY" -I -X utf8 - <<'PYINSTALL'
import filecmp
import os
from pathlib import Path
import shutil
import sys

source = Path(sys.prefix) / "share/joseph-copilot/skills/joseph-copilot"
parent = Path(os.environ["COPILOT_PROJECT"]) / ".agents/skills"
parent.mkdir(parents=True, exist_ok=True)
dest = parent / "joseph-copilot"
shutil.copytree(source, dest)
for name in ("SKILL.md", "data.md", "evaluation.md", "lesson.md"):
    assert filecmp.cmp(source / name, dest / name, shallow=False)
print("Prepared:", dest)
PYINSTALL
)
```

For the optional related Skill, apply the same exclusive-copy and comparison
checks to `joseph-robustness/SKILL.md`. On other platforms use the host's
installer or manual import instructions with the same non-overwrite rule. In
all cases restart the host and verify the selected Skill source and discovery.

Before an upgrade, record and preserve the old absolute interpreter, full
commit and Skill source. Select an explicit new target full commit; do not use
the default release as an implicit downgrade. Repeat creation and verification
with a **new** slot and that commit. Keep the old slot and its Skill
registration available. Only
switch after all checks succeed: select the new interpreter and matching Skill
in the host, restart the session, confirm the loaded Skill source and rerun
`doctor`. If either selection or verification fails, restore both old
selections. Keep research directories outside candidate slots.

To roll back later, select the recorded previous interpreter and its matching
Skill source, restart the host session, verify the loaded source, and run
`doctor` with that interpreter. Do not delete either candidate or research
outputs until you have independently decided they are no longer needed.
