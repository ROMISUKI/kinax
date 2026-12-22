"""Build the offline x64 desktop app. Python 3.10+, Pillow, PyMuPDF, Node.js, WebView2 SDK."""
from pathlib import Path
import base64
import gzip
import hashlib
import os
import subprocess
import sys
import tempfile
import pymupdf
from PIL import Image

ROOT = Path(__file__).resolve().parent
SRC = ROOT / "src"
DIST = ROOT / "dist"
VERSION = "1.0.4314.35"
SDK = Path(sys.argv[1]) if len(sys.argv) > 1 else Path.home() / ".nuget/packages/microsoft.web.webview2" / VERSION
PARTS = {
    "lib/net462/Microsoft.Web.WebView2.Core.dll": "acdd517b951829f763d1255f32df1e6a936cb8623a7ebff6b8b24172dede6bd6",
    "lib/net462/Microsoft.Web.WebView2.WinForms.dll": "c66437f80886aecf074804b61af4cc10ad90a95310c8e0a717f31ea377c26b03",
    "runtimes/win-x64/native/WebView2Loader.dll": "d3fce90bdeecb08596e377dea6a316354dd8949e32ff09b89d51be00c14e21b6",
    "LICENSE.txt": "0af8f1b807512aae39c2ac1aa4d0cae65cabecb6fd554b8439a5162a0d6eca55",
    "NOTICE.txt": "106423785c5b7eba0a8e61d1837f2132e9c828e20ad530f565d981c1df60dd90",
}


def icon(path, svg):
    with pymupdf.open(stream=svg, filetype="svg") as doc:
        pix = doc[0].get_pixmap(matrix=pymupdf.Matrix(4, 4), alpha=True)
    # MuPDF returns premultiplied alpha; ICO expects straight alpha.
    image = Image.frombytes("RGBa", (pix.width, pix.height), pix.samples).convert("RGBA")
    image.save(path, sizes=[(n, n) for n in (16, 20, 24, 32, 48, 64, 128, 256)])


def build():
    if not SDK.is_dir():
        raise SystemExit(f"Pass the extracted Microsoft.Web.WebView2 {VERSION} directory: py -3 build.py <sdk-dir>")
    csc = Path(os.environ["WINDIR"]) / "Microsoft.NET/Framework64/v4.0.30319/csc.exe"
    DIST.mkdir(exist_ok=True)
    with tempfile.TemporaryDirectory(dir=DIST) as stage:
        tmp = Path(stage)
        svg = (ROOT / "icon/dir-c1-unified.svg").read_bytes()
        icon(tmp / "app.ico", svg)
        exe = tmp / "EMA.exe"
        args = [csc, "/nologo", "/target:winexe", "/platform:x64", "/optimize+", "/codepage:65001",
                "/utf8output", f"/out:{exe}", f"/win32manifest:{SRC / 'app.manifest'}", f"/win32icon:{tmp / 'app.ico'}",
                "/reference:System.Windows.Forms.dll", "/reference:System.Drawing.dll", "/reference:System.Web.Extensions.dll"]
        notices = [f"Microsoft WebView2 SDK {VERSION}"]
        resources = {}
        for rel, sha in PARTS.items():
            file = SDK / rel
            data = file.read_bytes()
            if hashlib.sha256(data).hexdigest() != sha:
                raise ValueError(f"SDK {VERSION} integrity check failed: {file.name}")
            if rel.endswith(".txt"):
                notices.append(data.decode("utf-8-sig"))
            else:
                resources[file.name] = data
                if rel.startswith("lib/"):
                    args.append(f"/reference:{file}")
        resources["notices"] = "\n\n".join(notices).encode()
        for name in ["index.html", "core.js", "consistency.js", "app.js", "consistency-view.js", "style.css"]:
            if name.endswith(".js"):
                subprocess.run(["node", "--check", SRC / name], check=True)
            resources[name] = (SRC / name).read_bytes()
        resources["index.html"] = resources["index.html"].replace(b"{{icon}}", base64.b64encode(svg))
        for key, data in resources.items():
            path = tmp / (key + ".gz")
            path.write_bytes(gzip.compress(data, mtime=0))
            args.append(f"/resource:{path},YJ.{key}")
        subprocess.run(args + sorted(SRC.glob("*.cs")), check=True, env=dict(os.environ, TEMP=stage, TMP=stage))
        final = DIST / exe.name
        exe.replace(final)
        (DIST / "THIRD-PARTY-NOTICES.txt").write_bytes(resources["notices"])
        print(final, final.stat().st_size, hashlib.sha256(final.read_bytes()).hexdigest())


if __name__ == "__main__":
    build()
