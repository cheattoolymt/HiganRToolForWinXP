"""Run from an x86 MSVC tools prompt. Package only a clean, pinned release."""
import hashlib
import os
from pathlib import Path
import shutil
import subprocess
import sys
import tempfile
from urllib.request import urlopen
from zipfile import ZipFile, ZIP_DEFLATED

import pefile

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[1]
ID = "HiganRToolForWinXP.LanHttp"
URL = "https://github.com/Mako-th/HiganRTool/releases/download/v1.3.1/HiganRTool-v1.3.1.zip"
ZIP_SHA256 = "947ac4bec7b910cec2e8647b36d4e1f1667b3ba1e622ab11dda8b2320ef1da87"
NAME = "HiganRToolForWinXP-Official-LAN-v1.3.1"


def imports(path):
    with pefile.PE(str(path), fast_load=True) as pe:
        pe.parse_data_directories(directories=[1])
        return {(mod.dll.decode().lower(), sym.name.decode())
                for mod in pe.DIRECTORY_ENTRY_IMPORT for sym in mod.imports}


def stage(archive, dest):
    if hashlib.sha256(archive.read_bytes()).hexdigest() != ZIP_SHA256:
        raise ValueError("Expected the original HiganRTool v1.3.1 ZIP from Mako-th")
    official = dest / "Official"
    official.mkdir()
    with ZipFile(archive) as z:
        for name in ("HiganRTool.exe", "HiganRTool.dll", "LICENSE.txt", "THIRD_PARTY_LICENSES.txt",
                     "README.txt", "README_en.txt", "HiganRTool.ini"):
            (official / name).write_bytes(z.read("HiganRTool/" + name))
    ini = official / "HiganRTool.ini"
    data = ini.read_bytes()
    for old, new in [(b"update_check = 1", b"update_check = 0"), (b"upnp = on", b"upnp = off"),
                     (b"stun = stun.cloudflare.com:3478", b"stun ="),
                     (b"stun2 = stun.l.google.com:19302", b"stun2 ="), (b"ipv6 = on", b"ipv6 = off")]:
        if data.count(old) != 1:
            raise ValueError(f"Unexpected INI template: {old!r}")
        data = data.replace(old, new)
    ini.write_bytes(data)
    return imports(official / "HiganRTool.exe") | imports(official / "HiganRTool.dll")


def build(work, dest, symbols):
    game = dest / "Game"
    private = game / ID
    private.mkdir(parents=True)
    manifest = ID + ".manifest"
    shutil.copyfile(HERE / manifest, private / manifest)
    for app in ("th09", "Check-LAN"):
        shutil.copyfile(HERE / "game.manifest", game / (app + ".exe.manifest"))
    http = sorted(name for dll, name in symbols if dll == "winhttp.dll")
    (work / "offline.def").write_text("EXPORTS\n" + "\n".join(http) + "\n", encoding="ascii")
    (work / "imports.inc").write_text("".join(
        f'if (!check_api("{dll}", "{name}")) ok = false;\n' for dll, name in sorted(symbols)
    ), encoding="ascii")
    common = ["cl", "/nologo", "/O1", "/Zl", "/W4", "/I.", "/std:c++17"]
    link = ["/link", "/nodefaultlib", "kernel32.lib", "/machine:x86", "/manifest:no",
            "/dynamicbase", "/nxcompat", "/safeseh", "/subsystem:console,5.01"]
    lib = private / "winhttp.dll"
    check = game / "Check-LAN.exe"
    subprocess.run([*common, str(HERE / "offline.cpp"), *link, "/dll", "/noentry",
                    "/def:offline.def", "/implib:offline.lib", f"/out:{lib}"], cwd=work, check=True)
    subprocess.run([*common, str(HERE / "check.cpp"), *link, "winhttp.lib",
                    "/entry:start", f"/out:{check}"], cwd=work, check=True)
    # Keep the game-free dynamic load test and all files it creates outside the ZIP.
    fixture = work / "test"
    shutil.copytree(game, fixture / "Game")
    shutil.copytree(dest / "Official", fixture / "Official")
    smoke = fixture / "Game" / "Load-Test.exe"
    shutil.copyfile(HERE / "game.manifest", smoke.with_suffix(".exe.manifest"))
    subprocess.run([*common, "/DTEST_OFFICIAL_DLL", str(HERE / "check.cpp"), *link,
                    "/entry:start", f"/out:{smoke}"], cwd=work, check=True)
    if any(dll == "winhttp.dll" for dll, _ in imports(smoke)):
        raise ValueError("Test host must not preload WinHTTP")
    subprocess.run([str(smoke)], cwd=smoke.parent, check=True, timeout=30)
    with pefile.PE(str(lib)) as pe:
        names = sorted(s.name.decode() for s in pe.DIRECTORY_ENTRY_EXPORT.symbols)
        if names != http or pe.OPTIONAL_HEADER.AddressOfEntryPoint or hasattr(pe, "DIRECTORY_ENTRY_TLS"):
            raise ValueError("Unexpected private assembly interface")
    if imports(lib) != {("kernel32.dll", "SetLastError")}:
        raise ValueError("Unexpected dependency in offline component")
    print(f"Checked {len(http)} HTTP exports and generated {len(symbols)} import checks")
    script = (HERE / "Start-LAN.cmd").read_text(encoding="ascii")
    (dest / "Start-LAN.cmd").write_text(script, encoding="ascii", newline="\r\n")
    (dest / "README-XP-LAN.txt").write_text((ROOT / "OFFICIAL-LAN.md").read_text(encoding="utf-8"),
                                           encoding="utf-8-sig", newline="\r\n")
    shutil.copyfile(ROOT / "LICENSE", dest / "LICENSE.txt")
    for path in HERE.iterdir():
        if path.is_file() and path.suffix in (".cpp", ".py", ".manifest", ".cmd"):
            (dest / "source").mkdir(exist_ok=True)
            shutil.copyfile(path, dest / "source" / path.name)
    subprocess.run(["cmd", "/d", "/c", "Start-LAN.cmd", "--check"], cwd=dest, check=True, timeout=45)


def main():
    if os.environ.get("VSCMD_ARG_TGT_ARCH") != "x86":
        raise SystemExit("Use the VS 2022 x86 Native Tools Command Prompt")
    out = ROOT / "build"
    out.mkdir(exist_ok=True)
    with tempfile.TemporaryDirectory(dir=out) as tmp:
        work = Path(tmp)
        dest = work / NAME
        dest.mkdir()
        if len(sys.argv) == 2:
            archive = Path(sys.argv[1])
        else:
            archive = work / "official.zip"
            with urlopen(URL, timeout=60) as response:
                archive.write_bytes(response.read())
        build(work, dest, stage(archive, dest))
        with ZipFile(out / (NAME + ".zip"), "w", ZIP_DEFLATED) as z:
            for path in sorted(dest.rglob("*")):
                if path.is_file():
                    z.write(path, path.relative_to(work))


if __name__ == "__main__":
    main()
