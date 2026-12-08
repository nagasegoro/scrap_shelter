"""配布用の zip を作る(他のサーバー管理者に渡す形)。

使い方: python -I -X utf8 tools/make_release.py
- 出力: work/scrap_shelter-<version>.zip(中のフォルダ名は scrap_shelter/)。<version> は fxmanifest.lua の version。
- 入れるもの: 動かすのに要るファイル(fxmanifest・config・bridge・client・server・locales・install(+ stream・assets があれば))・README・LICENSE・CHANGELOG。
- 入れないもの: 試験・開発の道具(tools/)、作業用(work/)、.git。
- 中止する場合: fxmanifest.lua に書いたファイル(スクリプト・files の glob)が無い / CHANGELOG に今の version の節が無い / README の版の記述とずれている。
"""
import re
import sys
import zipfile
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
manifest = (ROOT / "fxmanifest.lua").read_text(encoding="utf-8")
version = re.search(r"^version\s+'([^']+)'", manifest, re.M).group(1)

# 配布物に入れる(あるものだけ)
TOP_FILES = ["fxmanifest.lua", "config.lua", "README.md", "README.ja.md", "LICENSE", "CHANGELOG.md"]
DIRS = ["bridge", "client", "server", "shared", "locales", "install", "stream", "assets", "web"]

include = [f for f in TOP_FILES if (ROOT / f).is_file()]
for d in DIRS:
    include += [str(p.relative_to(ROOT)).replace("\\", "/") for p in sorted((ROOT / d).rglob("*"))
                if p.is_file() and "__pycache__" not in p.parts and p.suffix != ".pyc"]

problems = []

# fxmanifest.lua に書いたファイル(@ で始まる外部のものは除く)が、ぜんぶ入っているか
body = re.sub(r"--[^\n]*", "", manifest)
listed = [s for s in re.findall(r"'([^']+)'", body) if "/" in s or s.endswith(".lua") or s.endswith(".json")]
listed = [s for s in listed if not s.startswith("@") and not s.startswith("/") and "://" not in s and " " not in s]

for s in listed:
    if "*" in s:
        if not list(ROOT.glob(s)):
            problems.append(f"fxmanifest.lua の glob に合うファイルが無い: {s}")
    elif s not in include:
        problems.append(f"fxmanifest.lua に書いてあるファイルが、配布物に入らない: {s}")

# CHANGELOG に今の version の節があるか
changelog = (ROOT / "CHANGELOG.md").read_text(encoding="utf-8") if (ROOT / "CHANGELOG.md").is_file() else ""
if f"## [{version}]" not in changelog:
    problems.append(f"CHANGELOG.md に「## [{version}]」の節が無い")

# README の、版の目印(Status: ... (vX.Y.Z))と合っているか
for readme in ("README.md", "README.ja.md"):
    text = (ROOT / readme).read_text(encoding="utf-8")
    m = re.search(r"\(v(\d+\.\d+\.\d+)\)", text)
    if m and m.group(1) != version:
        problems.append(f"{readme} の版(v{m.group(1)})が、fxmanifest.lua の version({version})と違う")

if problems:
    sys.exit("中止:\n  " + "\n  ".join(problems))

out_dir = ROOT / "work"
out_dir.mkdir(exist_ok=True)
out = out_dir / f"scrap_shelter-{version}.zip"

with zipfile.ZipFile(out, "w", zipfile.ZIP_DEFLATED, compresslevel=9) as z:
    for rel in include:
        z.write(ROOT / rel, f"scrap_shelter/{rel}")

total = sum((ROOT / r).stat().st_size for r in include)
print(f"書き出し: {out}  {out.stat().st_size / 1e3:.0f} KB(展開後 {total / 1e3:.0f} KB、{len(include)} ファイル)")
