#!/usr/bin/env bash
# Build the GitHub release asset set for a tag.
#
# Usage: scripts/build-release-assets.sh v0.4.0 [OUT_DIR]
#
# Everything is read from the tag, not the working tree, so a dirty checkout
# cannot leak into a release. The output directory holds the source tarball,
# the installer, the example configs, the user docs and SHA256SUMS.
set -euo pipefail

ROOT="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
TAG="${1:?usage: $0 <tag> [out-dir]}"
OUT="${2:-$ROOT/dist/release-assets}"
VERSION="${TAG#v}"
PREFIX="hermes-reticulum-$VERSION"

git -C "$ROOT" rev-parse --verify "$TAG^{commit}" >/dev/null

TAG_VERSION="$(git -C "$ROOT" show "$TAG:pyproject.toml" | sed -n 's/^version = "\(.*\)"$/\1/p' | head -1)"
if [[ "$TAG_VERSION" != "$VERSION" ]]; then
    echo "✗ $TAG carries version $TAG_VERSION, not $VERSION" >&2
    exit 1
fi

rm -rf "$OUT"
mkdir -p "$OUT"

git -C "$ROOT" archive --format=tar.gz --prefix="$PREFIX/" -o "$OUT/$PREFIX.tar.gz" "$TAG"

for path in install.sh config/reticulum.conf config/env.example QUICKSTART.md README.md CHANGELOG.md LICENSE; do
    name="$(basename "$path")"
    git -C "$ROOT" show "$TAG:$path" > "$OUT/$name"
done

(
    cd "$OUT"
    sha256sum "$PREFIX.tar.gz" install.sh reticulum.conf env.example QUICKSTART.md README.md CHANGELOG.md LICENSE > SHA256SUMS
    sha256sum -c SHA256SUMS >/dev/null
)

echo "Release assets in $OUT:"
( cd "$OUT" && ls -1 )
echo
cat "$OUT/SHA256SUMS"
