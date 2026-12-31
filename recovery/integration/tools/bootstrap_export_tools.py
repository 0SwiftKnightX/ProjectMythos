#!/usr/bin/env python3
"""Install the pinned Linux-host tools used to export the recovered scene viewer.

Downloads are resumable and checked against publisher release/repository digests.
No Android/Godot project settings or original game files are modified here.
"""
import argparse
import hashlib
import json
import os
from pathlib import Path
import shutil
import stat
import subprocess
import tarfile
import zipfile


ROOT = Path(__file__).resolve().parents[2]
GOOGLE = "https://dl.google.com/android/repository/"
GODOT = "https://github.com/godotengine/godot/releases/download/4.3-stable/"
PACKAGES = [
    ("jdk17.tar.gz", "https://github.com/adoptium/temurin17-binaries/releases/download/jdk-17.0.21.1%2B2/OpenJDK17U-jdk_x64_linux_hotspot_17.0.21.1_2.tar.gz", "sha256", "0b0ac5eab6db6abaec68c9913bcddb31321e5da411c45073d520d9c125e6f7b4", "jdk17", 1),
    ("commandlinetools12.zip", GOOGLE + "commandlinetools-linux-11076708_latest.zip", "sha1", "d313adb7aedccf6cf0cfca51ec180f0059f5f8f8", "sdk/cmdline-tools/12.0", 1),
    ("platform34.zip", GOOGLE + "platform-34-ext12_r01.zip", "sha1", "ba80ccbcc29b29f25ac926a08c0b2777f0bce842", "sdk/platforms/android-34", 1),
    ("build-tools34.zip", GOOGLE + "build-tools_r34-linux.zip", "sha1", "d6d58e0c6925a9e4d9a541e84cd1f405c2f9d2a9", "sdk/build-tools/34.0.0", 1),
    ("platform-tools.zip", GOOGLE + "platform-tools_r37.0.4-linux.zip", "sha1", "ea47cb02c83c6194957d618fe62c3d68bccd7f38", "sdk/platform-tools", 1),
    ("cmake.zip", GOOGLE + "cmake-3.10.2-linux-x86_64.zip", "sha1", "439e8799bf59f724f104bf62784b2985f1bfe561", "sdk/cmake/3.10.2.4988404", 0),
    ("ndk23.zip", GOOGLE + "android-ndk-r23c-linux.zip", "sha1", "e5053c126a47e84726d9f7173a04686a71f9a67a", "sdk/ndk/23.2.8568313", 1),
    ("godot43.zip", GODOT + "Godot_v4.3-stable_linux.x86_64.zip", "sha512", "fd52bb4ba8acc30ca5accd1c566d470ad7282f891ccc0995dfafabcf92bcf76280ce182bf9d80ebd885f3ed2165d01e1fc3f2928436b15498dfbd98656c2a45a", "godot", 0),
    ("godot43-templates.tpz", GODOT + "Godot_v4.3-stable_export_templates.tpz", "sha512", "476366caf0fd45a8f24136cf9cf1dc0bc2b96f7c82d53e5f82200b55aefd07b286d283fd6f1ce29e0de70648c5a51d3b12f96c6d4fafd4e8c4878ecda6406d6a", "templates", 1),
]
TEMPLATES = {
    "version.txt", "android_debug.apk", "android_release.apk", "android_source.zip",
    "windows_debug_x86_64.exe", "windows_release_x86_64.exe",
    "linux_debug.x86_64", "linux_release.x86_64",
}


def digest(path, algorithm="sha256"):
    h = hashlib.new(algorithm)
    with path.open("rb") as stream:
        for block in iter(lambda: stream.read(1024 * 1024), b""):
            h.update(block)
    return h.hexdigest()


def download(path, url, algorithm, expected):
    if path.is_file() and digest(path, algorithm) == expected:
        return
    subprocess.run(["curl", "-fSL", "-C", "-", "--retry", "3", "--retry-delay", "3",
                    "--connect-timeout", "30", "--max-time", "1200", url, "-o", str(path)], check=True)
    actual = digest(path, algorithm)
    if actual != expected:
        raise RuntimeError(f"Publisher checksum mismatch for {path.name}: {actual}")


def extract_zip(archive, destination, strip, selected=None):
    destination.mkdir(parents=True, exist_ok=True)
    with zipfile.ZipFile(archive) as z:
        for member in z.infolist():
            parts = Path(member.filename).parts[strip:]
            if not parts or (selected and parts[-1] not in selected):
                continue
            target = destination.joinpath(*parts)
            if not target.resolve().is_relative_to(destination.resolve()):
                raise RuntimeError(f"Unsafe archive member: {member.filename}")
            if member.is_dir():
                target.mkdir(parents=True, exist_ok=True)
                continue
            target.parent.mkdir(parents=True, exist_ok=True)
            mode = member.external_attr >> 16
            if stat.S_ISLNK(mode):
                link = z.read(member).decode()
                if not (target.parent / link).resolve().is_relative_to(destination.resolve()):
                    raise RuntimeError(f"Unsafe archive symlink: {member.filename}")
                if target.exists() or target.is_symlink():
                    target.unlink()
                target.symlink_to(link)
            else:
                if target.is_symlink():
                    target.unlink()
                with z.open(member) as src, target.open("wb") as dst:
                    shutil.copyfileobj(src, dst)
                if mode:
                    target.chmod(mode & 0o777)


def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("--directory", type=Path, default=ROOT / "ci/android")
    args = p.parse_args()
    root = args.directory.resolve()
    root.mkdir(parents=True, exist_ok=True)
    receipts = []
    for name, url, algorithm, expected, folder, strip in PACKAGES:
        path = root / name
        download(path, url, algorithm, expected)
        destination = root / folder
        if folder == "templates":
            destination = Path(os.environ.get("XDG_DATA_HOME", Path.home() / ".local/share")) / "godot/export_templates/4.3.stable"
        marker = root / (name + ".installed.json")
        if not marker.exists() or not destination.is_dir():
            print(f"Installing {name}", flush=True)
            if name.endswith(".tar.gz"):
                destination.mkdir(parents=True, exist_ok=True)
                with tarfile.open(path) as t:
                    for member in t.getmembers():
                        parts = Path(member.name).parts[strip:]
                        if not parts:
                            continue
                        member.name = "/".join(parts)
                        t.extract(member, destination, filter="data")
            else:
                extract_zip(path, destination, strip, TEMPLATES if folder == "templates" else None)
            marker.write_text(json.dumps({"digest": expected, "destination": str(destination)}))
        receipts.append({"name": name, "url": url, "digest_algorithm": algorithm, "publisher_digest": expected, "sha256": digest(path), "destination": str(destination)})
    # Real rendering checks use this publisher-verified Debian Xvfb package.
    display_root = ROOT / "ci/xvfb"
    display_root.mkdir(parents=True, exist_ok=True)
    display_archive = display_root / "xvfb.deb"
    display_url = "https://deb.debian.org/debian/pool/main/x/xorg-server/xvfb_21.1.16-1.3+deb13u4_amd64.deb"
    display_digest = "893d87bf159b6de077a929fc796a73c39f837d45310b2076e3eeebebb80552b6"
    download(display_archive, display_url, "sha256", display_digest)
    if not (display_root / "root/usr/bin/Xvfb").is_file():
        subprocess.run(["dpkg-deb", "-x", str(display_archive), str(display_root / "root")], check=True)
    receipts.append({"name": "xvfb.deb", "url": display_url, "sha256": display_digest, "destination": str(display_root / "root")})
    # This is a local development signing certificate, not a production identity.
    key = root / "debug.keystore"
    if not key.exists():
        subprocess.run([str(root / "jdk17/bin/keytool"), "-genkeypair", "-keystore", str(key),
                        "-storepass", "android", "-keypass", "android", "-alias", "androiddebugkey",
                        "-keyalg", "RSA", "-keysize", "2048", "-validity", "10000",
                        "-dname", "CN=Android Debug,O=Project Mythos Development,C=US", "-noprompt"], check=True)
    config = root / "godot-config/godot"
    config.mkdir(parents=True, exist_ok=True)
    settings = {
        "export/android/java_sdk_path": str(root / "jdk17"),
        "export/android/android_sdk_path": str(root / "sdk"),
        "export/android/debug_keystore": str(key),
        "export/android/debug_keystore_user": "androiddebugkey",
        "export/android/debug_keystore_pass": "android",
    }
    (config / "editor_settings-4.3.tres").write_text('[gd_resource type="EditorSettings" format=3]\n\n[resource]\n' + "\n".join(k + " = " + json.dumps(v) for k, v in settings.items()) + "\n")
    env = {**os.environ, "JAVA_HOME": str(root / "jdk17")}
    commands = [
        [str(root / "jdk17/bin/javac"), "-version"],
        [str(root / "sdk/cmdline-tools/12.0/bin/sdkmanager"), "--version"],
        [str(root / "sdk/platform-tools/adb"), "version"],
        [str(root / "sdk/build-tools/34.0.0/aapt2"), "version"],
        [str(root / "godot/Godot_v4.3-stable_linux.x86_64"), "--version"],
    ]
    for command in commands:
        subprocess.run(command, env=env, check=True, timeout=60)
    result = {"status": "passed", "godot": "4.3-stable", "jdk": "17.0.21.1+2", "packages": receipts,
              "scope": "Linux-host export tools. Downloading/installing tools uses the network; exported application is separately checked for offline behavior."}
    (root / "export-toolchain.json").write_text(json.dumps(result, indent=2) + "\n")
    print(json.dumps({"status": "passed", "manifest": str(root / "export-toolchain.json")}))


if __name__ == "__main__":
    main()
