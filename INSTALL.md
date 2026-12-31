# Install, upgrade and rollback

## Start with 四宽基趋势轮动

[从规则到真实历史模拟](skills/joseph-copilot/SKILL.md#four-etf-rotation)。
没有数据也能先讨论如何比较选强和退出，列出缺口。安装不含行情或策略运行器。
要加载本课，选含本节教程的公开完整提交，替换下方默认提交并核验实际加载的 Skill。
旧版 v0.1.5 不含本课。

- 从头模拟只用用户指定的授权可信工作区。核验源码、锁定环境和授权数据，
  从工作区 `README.md` 读取规则、预检和回放参数。预检通过后另用新目录回放。
- 已有完整单账户结果时，从原 `manifest.json` 和配置核对策略身份，
  用下方核验过的解释器复评，替换尖括号路径。
  `joseph-copilot evaluate <目录>/mini --target mini --output <新目录>`
  读新目录的 `run.json` 核对区间和实例数，再看 `report.html`。不上传行情、账户、路径或密钥。

## Installation prerequisites

Use Python 3.11 or newer, Git, a working `venv` and pip, and network access to
the public repository and its dependencies. Check `python3 --version` and
`git --version` on macOS/Linux, or `py -3 --version` and `git --version` in
PowerShell. If a prerequisite is missing, install it using your operating
system's instructions and stop until those commands work. No administrator or
global Python installation is needed for the steps below.

The default below installs release v0.1.6 and its bundled Skills, pinned to
its full Git commit. Newer guide or Skill features are not implied for older
releases.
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
export COPILOT_COMMIT=2bd821bd6135f1dbb783c2f620287734ece3afdc
export COPILOT_SLOT="$HOME/copilot installs/v0.1.6-first"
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
$env:COPILOT_COMMIT = '2bd821bd6135f1dbb783c2f620287734ece3afdc'
$env:COPILOT_SLOT = Join-Path $HOME 'copilot installs/v0.1.6-first'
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
repositories (about eight at v0.1.6) and can take several minutes (roughly
4–5 minutes on a typical connection). If it fails, keep the failed directory
and retry from a new candidate slot.

## Verify the candidate

By default verify source, Skills and doctor. Record the printed paths and commit.
Only for an explicit synthetic installation self-check, change `check_demo=no`
to `check_demo=yes` or `$checkDemo = $false` to `$checkDemo = $true` below.
This also enables the full receipt. Stop on any error.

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
check_demo=no
if [ "$check_demo" = yes ]; then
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
fi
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
$checkDemo = $false
if ($checkDemo) {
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
}
```

If enabled, inspect `demo/report.html`, `demo/metrics.csv`, and `demo/run.json`
under the candidate directory; all must exist and the run must be synthetic.
`receipt.json` appears only after these checks pass. These are test outputs, not
research results. If any check fails, stop and keep the previous environment, its
Skills and all research files unchanged.

## Batch diagnostics

The default v0.1.6 release includes the extended diagnostics. On older
commits, check the selected commit and `doctor --help` before using new
options.
`free_path` covers offline evaluation. `funded_account` checks for an existing
result reader. Neither runs `joseph batch` or verifies data access.

Read `platform_capabilities.batch_generation` in the producer environment.
`unavailable` indicates a missing Mini installation or command module.
`unverified` needs a separate run. Native Windows is `unsupported` for
generation with these pins. For Linux or WSL, keep the shared configuration
and cache on a native Linux filesystem with appropriate permissions.

If generation failed, consult `platform_capabilities.batch_error_hints`.
For `runtime configuration failed`, use the producer's absolute Mini launcher
to distinguish secure file access failures from configuration errors. If this
slot was used for generation, run `"$COPILOT_SLOT/venv/bin/joseph-mini" runtime-check`
on Linux or macOS, or `& "$env:COPILOT_SLOT\venv\Scripts\joseph-mini.exe" runtime-check`
in PowerShell. Stop on a nonzero exit.

For `data access failed` with `OSError`, check the
storage location, permissions and free space. The message alone cannot
identify the cause. Keep raw logs and configuration private. Retry the
original run, then evaluate its complete directory with `--target mini`.

## Use and switch

Record the verified interpreter path, commit, Skill directory and any demo result
as one candidate. Only the optional full check writes them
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

### WorkBuddy source check

From the project root, use the verified interpreter shown above. For
example, on PowerShell, if `doctor --help` lists `--workbuddy-project`, run

```powershell
& $env:COPILOT_PY -I -X utf8 -m joseph_copilot.copilot doctor --workbuddy-project .
```

This opt-in check compares the expected files for the bundled Skills under
`.workbuddy/skills` in the project and home directories. Keep its local
paths and SHA-256 hashes private. Check `workbuddy.warnings` even on exit
code zero. If either copy is incomplete or unsafe to read, a null `conflict`
means the comparison is inconclusive. A user copy can shadow a project copy. Preserve both, select
the intended source using the host's controls and restart the session.
If WorkBuddy reports the actual source, append `--loaded-skill "FULL_PATH_TO_SKILL.md"`
using that path. `workbuddy.loaded` records the supplied path and matches it
against the two locations. Copilot cannot observe host selection directly.
If the source is unknown or differs from the intended revision, keep the
switch pending.

### Other hosts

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

For optional Skills, apply the same exclusive-copy and comparison checks to
`joseph-robustness/SKILL.md` and, on revisions that include it,
`joseph-batch-preflight/SKILL.md`. The latter ships in the default v0.1.6 and
requires that commit or newer. Verify this extra file under the printed Skill
directory before importing it. On other platforms use the host's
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
