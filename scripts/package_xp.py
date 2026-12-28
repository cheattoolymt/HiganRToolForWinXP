"""Produce the fork's standalone downloads and their matching Windows ZIP."""
import hashlib
import re
from zipfile import ZipFile, ZIP_DEFLATED


def windows_text(s):
    return s.replace("\r\n", "\n").replace("\n", "\r\n").encode("utf-8-sig")


def manual(path):
    s = path.read_text(encoding="utf-8")
    s = re.sub(r"<!-- zip:skip -->.*?<!-- /zip:skip -->", "", s, flags=re.S)
    s = re.sub(r"<!-- zip:only\n(.*?)\n-->", r"\1", s, flags=re.S)
    return windows_text(re.sub(r"\n{3,}", "\n\n", s).strip() + "\n")


def package_release(root, build, metadata):
    version = next(p["version"] for p in metadata["packages"] if p["name"] == "higanrtool_loader")
    folder = root / "build" / "release"
    folder.mkdir(parents=True, exist_ok=True)
    assets = {
        name: (build / name).read_bytes()
        for name in ("HiganRTool.exe", "HiganRTool.dll", "HiganRTool_replay_fix.exe")
    }
    for name in ("LICENSE.txt", "THIRD_PARTY_LICENSES.txt"):
        assets[name] = windows_text((build / name).read_text(encoding="utf-8-sig"))
    assets["README.txt"] = manual(root / "README.md")
    assets["README_en.txt"] = manual(root / "README.en.md")
    for name, data in assets.items():
        (folder / name).write_bytes(data)

    # Never ship local settings, player names, logs or paths from the build directory.
    ini = (root / "scripts/dist/HiganRTool.ini").read_text(encoding="utf-8")
    ini = re.sub(r"^; 更新の確認.*$", "; HiganRToolForWinXP は手動更新です。", ini, flags=re.M)
    ini = ini.replace("update_check = 1", "update_check = 0")
    if "update_check = 0" not in ini:
        raise ValueError("Missing update setting in the distribution template")
    bundled = {**assets, "HiganRTool.ini": ini.replace("\n", "\r\n").encode("utf-8")}
    archive = folder / f"HiganRTool-v{version}.zip"
    with ZipFile(archive, "w", compression=ZIP_DEFLATED) as z:
        for name, data in bundled.items():
            z.writestr("HiganRToolForWinXP/" + name, data)
    with ZipFile(archive) as z:
        for name, data in bundled.items():
            if z.read("HiganRToolForWinXP/" + name) != data:
                raise ValueError(f"ZIP content mismatch: {name}")

    # A checksum list for manual downloads. The fork does not use the upstream updater.
    assets[archive.name] = archive.read_bytes()
    checksums = "".join(f"{hashlib.sha256(data).hexdigest()}  {name}\n"
                        for name, data in sorted(assets.items()))
    (folder / "manifest.txt").write_text(checksums, encoding="ascii", newline="\n")
    print(archive)
