"""Build and audit the x86 XP client. Run on the build PC, not on XP."""
import argparse
import hashlib
import json
import os
from pathlib import Path
import shutil
import subprocess
import urllib.request
import zipfile

import pefile

ROOT = Path(__file__).resolve().parents[1]
TARGET = "i686-pc-windows-msvc"
CACHE = ROOT / "target" / "xp-tools"
OUT = ROOT / "build" / "xp"
YY = "https://raw.githubusercontent.com/Chuyu-Team/YY-Thunks/b41fb80b8d316581eec0959600aeb0e7339d0e5e"


def fetch(name, url, expected):
    path = CACHE / name
    if not path.exists():
        with urllib.request.urlopen(url, timeout=90) as response:
            data = response.read()
    else:
        data = path.read_bytes()
    if hashlib.sha256(data).hexdigest() != expected:
        raise ValueError(f"SHA-256 mismatch for {path}")
    if not path.exists():
        path.write_bytes(data)
    return path


def xp_exports():
    database = fetch(
        "5.1.2600.txt", YY + "/src/YY.Depends.Analyzer/Config/x86/5.1.2600.txt",
        "3b050a47046c6a0ee8b48222f8c4bff842739dbcf02c61f195f4a451e1691d6f",
    )
    exports = {}
    for line in database.read_text(encoding="utf-8").splitlines():
        if line.startswith("["):
            symbols = exports.setdefault(line[1:-1].lower(), set())
        elif line:
            ordinal, _, name = line.partition("=")
            symbols.add("#" + ordinal)
            if name:
                symbols.add(name)
    return exports


def audit(path, exports):
    with pefile.PE(str(path), fast_load=True) as pe:
        header = pe.OPTIONAL_HEADER
        if pe.FILE_HEADER.Machine != 0x14C or header.Magic != 0x10B:
            raise ValueError(f"{path}: expected i386 PE32")
        if (header.MajorSubsystemVersion, header.MinorSubsystemVersion) != (5, 1):
            raise ValueError(f"{path}: expected subsystem version 5.01")
        # ASLR, DEP, CFG remain enabled on systems that enforce them.
        if header.DllCharacteristics & 0x4140 != 0x4140:
            raise ValueError(f"{path}: missing DYNAMIC_BASE, NX_COMPAT or GUARD_CF")
        pe.parse_data_directories(directories=[pefile.DIRECTORY_ENTRY["IMAGE_DIRECTORY_ENTRY_IMPORT"]])
        count, missing = 0, []
        for entry in pe.DIRECTORY_ENTRY_IMPORT:
            dll = entry.dll.decode("ascii").lower()
            for symbol in entry.imports:
                count += 1
                name = symbol.name.decode("ascii") if symbol.name else f"#{symbol.ordinal}"
                if name not in exports.get(dll, set()):
                    missing.append(f"{dll}!{name}")
        if missing:
            raise ValueError(f"{path}: unavailable on XP: {', '.join(missing)}")
        print(f"{path.name}: PE32 5.01, {count} imports checked")


def notices(packages):
    license_file = fetch(
        "YY-Thunks-LICENSE", YY + "/LICENSE",
        "09a1c20e9b40e3bbfff81e0ddc1209265f55eba07cd072c5a1bc755a134579b3",
    )
    texts = ["YY-Thunks 1.2.3", license_file.read_text(encoding="utf-8")]
    for pkg in packages:
        if pkg["source"] is None:
            continue
        texts.append(f'{pkg["name"]} {pkg["version"]} ({pkg["license"]})')
        for file in sorted(Path(pkg["manifest_path"]).parent.iterdir()):
            if file.name.lower().startswith(("license", "copyright")) and file.is_file():
                texts.append(file.read_text(encoding="utf-8"))
    return "\n\n".join(texts)


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--package", action="store_true", help="Build public release assets")
    args = parser.parse_args()
    os.chdir(ROOT)
    CACHE.mkdir(parents=True, exist_ok=True)
    package = fetch(
        "yy-thunks.1.2.3.nupkg",
        "https://api.nuget.org/v3-flatcontainer/yy-thunks/1.2.3/yy-thunks.1.2.3.nupkg",
        "b6bd2e5cb854c4c822b1ceec46a14f8e9af7dc017d0d24e142ec2b6183d95685",
    )
    obj = CACHE / "YY_Thunks_for_WinXP.obj"
    with zipfile.ZipFile(package) as archive:
        data = archive.read("build/native/objs/x86/" + obj.name)
    if not obj.exists() or obj.read_bytes() != data:
        obj.write_bytes(data)

    exports = xp_exports()
    metadata = json.loads(subprocess.check_output([
        "cargo", "metadata", "--locked", "--format-version", "1", "--filter-platform", TARGET,
    ]))
    features = ["higanrtool_dll/dist"]
    env = {**os.environ, "HIGAN_XP_THUNKS": str(obj)}
    if args.package:
        features.append("higanrtool_loader/dist")
        # Dedicated fork build ID. Peers also compare the actual DLL fingerprint.
        env["HIGANR_BUILD_NUMBER"] = "520480"
    cargo_home = Path(os.environ.get("CARGO_HOME", Path.home() / ".cargo"))
    remap = [f"--remap-path-prefix={cargo_home}=cargo", f"--remap-path-prefix={ROOT}=."]
    subprocess.run([
        "cargo", "--config", f"target.{TARGET}.rustflags=" + json.dumps(remap),
        "build", "--release", "--locked", "--target", TARGET,
        "-p", "higanrtool_loader", "-p", "higanrtool_dll", "-p", "higanrtool_replay_fix",
        "--features", ",".join(features),
    ], env=env, check=True)
    release = Path(metadata["target_directory"]) / TARGET / "release"
    files = {"higanrtool_loader.exe": "HiganRTool.exe", "higanrtool.dll": "HiganRTool.dll"}
    files["replay_fix.exe"] = "HiganRTool_replay_fix.exe"
    for name in files:
        audit(release / name, exports)
    licenses = notices(metadata["packages"])
    OUT.mkdir(parents=True, exist_ok=True)
    for src, dst in files.items():
        shutil.copyfile(release / src, OUT / dst)
    if not (OUT / "HiganRTool.ini").exists():
        ini = Path("scripts/dist/HiganRTool.ini").read_bytes()
        (OUT / "HiganRTool.ini").write_bytes(ini.replace(b"update_check = 1", b"update_check = 0"))
    shutil.copyfile("LICENSE", OUT / "LICENSE.txt")
    shutil.copyfile("WINDOWS-XP.md", OUT / "README-XP.txt")
    (OUT / "THIRD_PARTY_LICENSES.txt").write_text(licenses, encoding="utf-8")
    if args.package:
        from package_xp import package_release
        package_release(ROOT, OUT, metadata)
    print(OUT)


if __name__ == "__main__":
    main()
