#!/usr/bin/env bash
set -euo pipefail
ROOT="${MYTHOS_TOOL_ROOT:-$HOME/.local/share/mythos-tools}"
mkdir -p "$ROOT"
sudo apt-get update
sudo apt-get install -y python3-venv git curl unzip openjdk-17-jdk jq
python3 -m venv "$ROOT/venv"
"$ROOT/venv/bin/pip" install UnityPy
# Install official release archives using GitHub release metadata; fail on missing assets.
install_release() {
  local repo="$1" pattern="$2" dest="$3" url
  url=$(curl -fsSL "https://api.github.com/repos/$repo/releases/latest" | jq -er --arg p "$pattern" '[.assets[] | select(.name | test($p; "i")) | .browser_download_url][0]')
  mkdir -p "$ROOT/$dest"
  curl -fL "$url" -o "$ROOT/$dest/release.zip"
  unzip -o "$ROOT/$dest/release.zip" -d "$ROOT/$dest"
}
install_release godotengine/godot '^Godot_v.*_linux.x86_64.zip$' godot
install_release AssetRipper/AssetRipper 'linux.*x64.*zip$' assetripper
install_release Perfare/Il2CppDumper 'Il2CppDumper.*zip$' il2cppdumper
"$ROOT/venv/bin/python" -c 'import UnityPy; print("UnityPy import OK")'
find "$ROOT/godot" -type f -name 'Godot*linux*x86_64' -exec chmod +x {} \; -exec {} --version \;
printf 'Bootstrap complete; Android SDK, export templates, native analysis runtime and device tests require separate verification.\n'
