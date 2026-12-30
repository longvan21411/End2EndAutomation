#!/usr/bin/env bash
# Offline Linux x86-64 build using reviewed, locally installed toolchains.
set -euo pipefail
cd "$(dirname "$0")/.."
: "${CHROMIUM_PATH:?Set CHROMIUM_PATH to the approved headless shell executable}"
test "$(node -p "require('./web/node_modules/playwright-core/package.json').version")" = '1.66.1'
stage=$(mktemp -d)
trap 'python3 -c "import shutil,sys;shutil.rmtree(sys.argv[1])" "$stage"' EXIT
mkdir -p "$stage"/{chrome,runner/node_modules,lib,lib64,tmp,usr/share/fonts,etc}
shell_dir=$(dirname "$CHROMIUM_PATH")
test "$(basename "$CHROMIUM_PATH")" = chrome-headless-shell
for resource in chrome-headless-shell ABOUT LICENSE.headless_shell deb.deps headless_command_resources.pak headless_lib_data.pak headless_lib_strings.pak hyphen-data icudtl.dat libEGL.so libGLESv2.so libvk_swiftshader.so libvulkan.so.1 locales rpm.deps v8_context_snapshot.bin vk_swiftshader_icd.json; do
    if test -e "$shell_dir/$resource"; then
        cp -r "$shell_dir/$resource" "$stage/chrome/"
    fi
done
cp -L "$(command -v node)" "$stage/node"
cp -r web/node_modules/{playwright-core,axe-core} "$stage/runner/node_modules/"
cp -r web/node_modules/{react,react-dom,scheduler,@typescript} "$stage/runner/node_modules/"
cp services/ai_agent/runner/suite.cjs "$stage/runner/"
cp services/ai_agent/runner/{browser.cjs,chat.json,inspect.cjs,accessibility.cjs,responsive.cjs,journey.cjs} "$stage/runner/"
cp -L /lib64/ld-linux-x86-64.so.2 "$stage/lib64/"
for file in "$(command -v node)" "$CHROMIUM_PATH"; do
    libs=$(ldd "$file")
    if grep -q 'not found' <<<"$libs"; then echo "$libs" >&2; exit 1; fi
    while read -r lib; do cp -L "$lib" "$stage/lib/"; done < <(awk '/=> \// {print $3}' <<<"$libs")
done
cp /usr/share/fonts/truetype/dejavu/DejaVuSans.ttf "$stage/usr/share/fonts/"
printf '<fontconfig><dir>/usr/share/fonts</dir><cachedir>/tmp</cachedir></fontconfig>' > "$stage/etc/fonts.conf"
cat > "$stage/Dockerfile" <<'DOCKER'
FROM scratch
COPY . /
ENV HOME=/tmp LD_LIBRARY_PATH=/lib FONTCONFIG_FILE=/etc/fonts.conf
USER 65532:65532
ENTRYPOINT ["/node","/runner/browser.cjs"]
DOCKER
docker build --network=none -q "$stage"
