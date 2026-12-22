"""Package a clean Git checkout and the tested Windows build into release assets."""
import hashlib
import io
import shutil
import subprocess
import sys
import tempfile
import zipfile
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
OUT = ROOT / "dist"
EMA = ROOT / "ema/dist"


def git(*args):
    return subprocess.check_output(["git", "-c", "core.autocrlf=false", *args], cwd=ROOT)


def build():
    if git("status", "--porcelain"):
        raise SystemExit("Commit changes first: packages must correspond to a clean checkout.")
    commit = git("rev-parse", "HEAD").strip()
    files = {}
    with zipfile.ZipFile(io.BytesIO(git("archive", "--format=zip", "HEAD:skills/kinax"))) as archive:
        for item in archive.infolist():
            if item.is_dir():
                continue
            path = Path(item.filename)
            if path.name not in {"LICENSE", "research-keys.env.example"} and path.suffix not in {
                    ".md", ".py", ".html"}:
                raise ValueError(f"Unexpected skill file: {path}")
            files[f"kinax/{item.filename}"] = archive.read(item)
    if files["kinax/LICENSE"] != git("show", "HEAD:LICENSE"):
        raise ValueError("The skill license must match the repository license")

    OUT.mkdir(exist_ok=True)
    with tempfile.TemporaryDirectory(dir=OUT) as tmp:
        stage = Path(tmp)
        exe = stage / "EMA.exe"
        shutil.copyfile(EMA / exe.name, exe)
        if not exe.read_bytes().startswith(b"MZ"):
            raise ValueError("Invalid Windows executable")
        assets = [exe]
        for filename in ("KINAX-Skill.zip", "KINAX-Windows.zip"):
            if filename == "KINAX-Windows.zip":
                files[exe.name] = exe.read_bytes()
                files["THIRD-PARTY-NOTICES.txt"] = (EMA / "THIRD-PARTY-NOTICES.txt").read_bytes()
            target = stage / filename
            with zipfile.ZipFile(target, "x") as bundle:
                bundle.comment = commit
                for name, data in sorted(files.items()):
                    bundle.writestr(zipfile.ZipInfo(name), data, compress_type=zipfile.ZIP_DEFLATED)
            with zipfile.ZipFile(target) as bundle:
                if sorted(bundle.namelist()) != sorted(files) or any(
                        bundle.read(k) != data for k, data in files.items()):
                    raise ValueError(f"Invalid ZIP: {filename}")
                if filename == "KINAX-Skill.zip":
                    bundle.extractall(stage)
                    subprocess.run([sys.executable, "-I", "-B", "-X", "utf8",
                                    stage / "kinax/scripts/setup_kinax.py", "--check"], check=True)
            assets.append(target)
        sums = stage / "SHA256SUMS.txt"
        sums.write_bytes("".join(f"{hashlib.sha256(p.read_bytes()).hexdigest()}  {p.name}\n"
                                 for p in assets).encode("ascii"))
        for path in [*assets, sums]:
            path.replace(OUT / path.name)
    print((OUT / sums.name).read_text("ascii"), end="")


if __name__ == "__main__":
    build()
