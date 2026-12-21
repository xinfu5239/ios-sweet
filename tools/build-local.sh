#!/usr/bin/env bash
# Build the SWEET/FP4 xnu kernel on your own Mac, the same way .github/workflows/xnu.yml
# does on GitHub (blacktop/darwin-xnu-build at the pinned commit + xnu/patches/*).
#
#   tools/build-local.sh [--to DIR] [--clean] [--fast] [--stop-on-error]
#
#   --to DIR         also put xnu-kernel.zip (kernel + SHA256SUMS, same layout as the CI
#                    artifact) in DIR, e.g. a shared folder the FP4 port folder syncs with
#   --clean          wipe the local build cache first (re-downloads xnu, KDK, deps: ~1 h)
#   --fast           skip re-installing xnu headers (only safe if no patch touched headers)
#   --stop-on-error  stop at the first compile error (default keeps going, like CI)
#
# Needs: macOS 14/15+ with Xcode 15/16 installed (Apple Silicon recommended; Intel works but
# Homebrew builds everything from source there), Homebrew, ~50 GB free, and sudo once for the
# Kernel Debug Kit install. Output: xnu/out/kernel.development.sweet (+ SHA256SUMS).
# The cache lives in .local-build/ (gitignored); the first run takes the longest.
set -euo pipefail

REPO=$(cd "$(dirname "$0")/.." && pwd)
WORK="${WORK:-$REPO/.local-build}"
DXB="$WORK/dxb"
OUT="$REPO/xnu/out"
TO=""
CLEAN=0
FAST=0
KEEP_GOING=1

while [ $# -gt 0 ]; do
	case "$1" in
	--to) TO=${2:?--to needs a directory}; shift ;;
	--clean) CLEAN=1 ;;
	--fast) FAST=1 ;;
	--stop-on-error) KEEP_GOING=0 ;;
	-h | --help) sed -n '2,18p' "$0" | sed 's/^# \{0,1\}//'; exit 0 ;;
	*) echo "unknown option: $1 (see --help)" >&2; exit 2 ;;
	esac
	shift
done

say() { printf '\n==> %s\n' "$*"; }
die() { printf 'error: %s\n' "$*" >&2; exit 1; }

# Same pins as CI, read from the workflow so the two never drift apart.
WF="$REPO/.github/workflows/xnu.yml"
DXB_REPO=$(sed -n 's/^  DXB_REPO: *//p' "$WF")
DXB_SHA=$(sed -n 's/^  DXB_SHA: *//p' "$WF")
[ -n "$DXB_REPO" ] && [ -n "$DXB_SHA" ] || die "could not read DXB_REPO/DXB_SHA from $WF"
export MACOS_VERSION=13.5 KERNEL_CONFIG=DEVELOPMENT MACHINE_CONFIG=SWEET

say "Checking the Mac"
[ "$(uname -s)" = Darwin ] || die "this script runs on macOS only"
XC=$(xcode-select -p 2>/dev/null || true)
case "$XC" in
*/Xcode*.app/Contents/Developer) ;;
*) die "full Xcode is not selected (xcode-select -p = '${XC:-none}'). Install Xcode from the App Store, then: sudo xcode-select -s /Applications/Xcode.app" ;;
esac
xcodebuild -version | head -1
xcrun --find iig >/dev/null || die "Xcode has no iig; run Xcode once to finish its setup"
echo "CPU: $(sysctl -n machdep.cpu.brand_string), $(sysctl -n hw.ncpu) cores, $(( $(sysctl -n hw.memsize) / 1073741824 )) GB RAM"
mkdir -p "$WORK"
FREE_GB=$(df -g "$WORK" | awk 'NR==2 {print $4}')
echo "Free disk: ${FREE_GB} GB"
[ "$FREE_GB" -ge 25 ] || die "need at least 25 GB free (50 GB for a first build)"

say "Homebrew tools"
command -v brew >/dev/null || die "install Homebrew first: https://brew.sh"
BIN="$(brew --prefix)/bin"
export HOMEBREW_NO_AUTO_UPDATE=1 HOMEBREW_NO_INSTALL_UPGRADE=1 HOMEBREW_NO_INSTALLED_DEPENDENTS_CHECK=1
missing=""
for f in jq cmake ninja gum; do command -v "$f" >/dev/null || missing="$missing $f"; done
brew list --formula bash >/dev/null 2>&1 || missing="$missing bash"
if [ -n "$missing" ]; then
	echo "installing:$missing"
	# shellcheck disable=SC2086
	brew install $missing
fi
# build.sh only checks that xcodes exists (Xcode is already installed), as in CI.
if ! command -v xcodes >/dev/null; then
	printf '#!/bin/sh\nexit 0\n' >"$BIN/xcodes"
	chmod +x "$BIN/xcodes"
fi

if [ "$CLEAN" = 1 ]; then
	say "Removing $WORK"
	rm -rf "$WORK"
	mkdir -p "$WORK"
fi

say "darwin-xnu-build @ ${DXB_SHA:0:12}"
if [ ! -d "$DXB/.git" ]; then
	git init -q "$DXB"
fi
if [ "$(git -C "$DXB" rev-parse -q --verify HEAD 2>/dev/null || true)" != "$DXB_SHA" ]; then
	git -C "$DXB" fetch -q --depth 1 "$DXB_REPO" "$DXB_SHA"
	git -C "$DXB" checkout -q -f FETCH_HEAD
fi
# Restore blacktop's own files (patches dir, build.sh) before adding ours again.
git -C "$DXB" checkout -q -- build.sh patches
git -C "$DXB" clean -qfd -- patches
# libfirehose_kernel is built arm64e-only; the SWEET kernel is plain arm64 (same edit as CI).
sed -i '' 's/ARCHS="x86_64 arm64e" VALID_ARCHS="x86_64 arm64e"/ARCHS="x86_64 arm64e arm64" VALID_ARCHS="x86_64 arm64e arm64"/' "$DXB/build.sh"
grep -q 'VALID_ARCHS="x86_64 arm64e arm64"' "$DXB/build.sh" || die "build.sh arch edit did not apply"
cp "$REPO"/xnu/patches/*.patch "$REPO"/xnu/patches/*.sh "$DXB/patches/"
echo "$(ls "$REPO"/xnu/patches/*.patch | wc -l | tr -d ' ') patches copied"

# build.sh skips a patch whose 'git apply --check' fails, so a tree patched by an earlier
# run would silently keep the OLD version of a patch we changed. Start from clean xnu.
if [ -d "$DXB/xnu/.git" ]; then
	say "Resetting the xnu source tree"
	git -C "$DXB/xnu" reset -q --hard
	git -C "$DXB/xnu" clean -qfdx
	if [ "$FAST" = 0 ]; then
		rm -f "$DXB/fakeroot/.xnu_headers_installed"
	fi
fi

say "Building (log: $WORK/build.log). First run downloads the KDK and asks for sudo once."
START=$(date +%s)
export MAKEFLAGS=""
[ "$KEEP_GOING" = 1 ] && MAKEFLAGS="-k"
set +e
(cd "$DXB" && bash build.sh) 2>&1 | tee "$WORK/build.log"
RC=${PIPESTATUS[0]}
set -e
MIN=$(( ($(date +%s) - START) / 60 ))

K="$DXB/fakeroot/System/Library/Kernels/kernel.development.sweet"
if [ "$RC" != 0 ] || [ ! -f "$K" ]; then
	grep -nE ' error: |^make.*Error ' "$WORK/build.log" | head -20 || true
	die "build failed after ${MIN} min (exit $RC); see $WORK/build.log"
fi
if [ "$(stat -f %m "$K")" -lt "$START" ]; then
	die "build.sh finished but the kernel was not rebuilt (old file from an earlier run); see $WORK/build.log"
fi

say "Collecting"
mkdir -p "$OUT"
cp -f "$K" "$OUT/"
(cd "$OUT" && shasum -a 256 kernel.development.sweet >SHA256SUMS && cat SHA256SUMS)
if [ -n "$TO" ]; then
	mkdir -p "$TO"
	rm -f "$TO/xnu-kernel.zip"
	(cd "$OUT" && zip -q "$TO/xnu-kernel.zip" kernel.development.sweet SHA256SUMS)
	echo "wrote $TO/xnu-kernel.zip"
fi
echo "Done in ${MIN} min: $OUT/kernel.development.sweet"
