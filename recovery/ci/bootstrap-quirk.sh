#!/usr/bin/env bash
# Installs analysis tools only. No game assets or behavior are changed.
set -euo pipefail
mythos_root="${MYTHOS_TOOL_ROOT:-$HOME/.local/share/mythos-tools}"
mkdir -p "$mythos_root/bin" "$mythos_root/manifests"
test "$(uname -s)" = Linux
test "$(uname -m)" = x86_64
if [[ "${MYTHOS_SKIP_APT:-0}" != 1 ]]; then
  privilege=()
  if [[ "$(id -u)" != 0 ]]; then privilege=(sudo); fi
  "${privilege[@]}" apt-get update
  "${privilege[@]}" apt-get install -y --no-install-recommends ca-certificates python3-venv git curl unzip xz-utils openjdk-17-jdk jq
fi
for required in python3 curl unzip tar jq java; do command -v "$required" >/dev/null; done
python3 -m venv "$mythos_root/venv"
"$mythos_root/venv/bin/python" -m pip install --disable-pip-version-check UnityPy==1.26.2 pyelftools==0.33 capstone==5.0.9
install_release() {
  local repo="$1" tag="$2" pattern="$3" dest="$4" metadata selection name url digest archive
  metadata="$mythos_root/manifests/$dest-release.json"
  curl -fsSL --retry 3 --connect-timeout 20 --max-time 300 "https://api.github.com/repos/$repo/releases/tags/$tag" -o "$metadata"
  selection=$(jq -er --arg p "$pattern" '[.assets[] | select(.name | test($p))] | if length == 1 then .[0] else error("Expected exactly one platform asset") end' "$metadata")
  name=$(jq -r .name <<<"$selection")
  url=$(jq -r .browser_download_url <<<"$selection")
  digest=$(jq -r '.digest // empty' <<<"$selection")
  mkdir -p "$mythos_root/$dest"
  archive="$mythos_root/$dest/$name"
  curl -fsSL --retry 3 --connect-timeout 20 --max-time 300 "$url" -o "$archive"
  if [[ "$digest" == sha256:* ]]; then
    printf '%s  %s\n' "${digest#sha256:}" "$archive" | sha256sum --check --status
  fi
  sha256sum "$archive" >> "$mythos_root/manifests/download-sha256.txt"
  case "$name" in
    *.zip) unzip -oq "$archive" -d "$mythos_root/$dest" ;;
    *.tar.xz|*.tar.gz) tar -xf "$archive" -C "$mythos_root/$dest" ;;
    *-Linux) chmod +x "$archive" ;;
    *) printf 'Unsupported archive: %s\n' "$name" >&2; return 1 ;;
  esac
}
# Match the existing project's Godot 4.3 export templates, not latest.
install_release godotengine/godot 4.3-stable '^Godot_v4\.3-stable_linux\.x86_64\.zip$' godot
# Linux AssetRipper now ships as tar.xz; Windows builds use ZIP.
install_release AssetRipper/AssetRipper 2.1.0 '^AssetRipper_linux_x64\.tar\.xz$' assetripper
# The portable net6 archive requires a separately installed runtime.
install_release Perfare/Il2CppDumper v6.7.46 '^Il2CppDumper-net6-v6\.7\.46\.zip$' il2cppdumper
install_release SamboyCoding/Cpp2IL 2022.0.7 '^Cpp2IL-2022\.0\.7-Linux$' cpp2il
curl -fsSL --retry 3 --connect-timeout 20 --max-time 90 https://dot.net/v1/dotnet-install.sh -o "$mythos_root/dotnet-install.sh"
bash "$mythos_root/dotnet-install.sh" --runtime dotnet --version 6.0.36 --install-dir "$mythos_root/dotnet" --no-path
export DOTNET_ROOT="$mythos_root/dotnet"
export PATH="$mythos_root/dotnet:$mythos_root/bin:$PATH"
chmod +x "$mythos_root/godot/Godot_v4.3-stable_linux.x86_64"
ln -sfn "$mythos_root/godot/Godot_v4.3-stable_linux.x86_64" "$mythos_root/bin/godot"
ln -sfn "$mythos_root/cpp2il/Cpp2IL-2022.0.7-Linux" "$mythos_root/bin/Cpp2IL"
"$mythos_root/venv/bin/python" -c 'import UnityPy, elftools, capstone; print("UnityPy", UnityPy.__version__, "ELF and disassembly imports OK")'
"$mythos_root/bin/godot" --headless --version
"$mythos_root/dotnet/dotnet" --list-runtimes
# Validate managed assembly and runtime; game input recovery remains a separate gate.
test -s "$mythos_root/il2cppdumper/Il2CppDumper.dll"
jq '.RequireAnyKey = false' "$mythos_root/il2cppdumper/config.json" > "$mythos_root/il2cppdumper/config.json.tmp"
mv "$mythos_root/il2cppdumper/config.json.tmp" "$mythos_root/il2cppdumper/config.json"
(cd "$mythos_root/il2cppdumper" && timeout 30 "$mythos_root/dotnet/dotnet" Il2CppDumper.dll </dev/null)
test -x "$mythos_root/assetripper/AssetRipper.GUI.Free"
timeout 30 "$mythos_root/assetripper/AssetRipper.GUI.Free" --version
timeout 30 "$mythos_root/bin/Cpp2IL" --help
"$mythos_root/venv/bin/python" -m pip freeze > "$mythos_root/manifests/python-requirements.txt"
printf 'Analysis tools installed at %s. Android SDK, export templates, native recovery and game acceptance still require their own verification.\n' "$mythos_root"
