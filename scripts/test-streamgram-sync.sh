#!/usr/bin/env bash
# Run with bash in a disposable directory, e.g. via the Python wrapper below.
set -euo pipefail
script="$(cd "$(dirname "$0")" && pwd)/sync-streamgram-desktop.sh"
if [[ $# == 0 ]]; then
    exec python3 -c 'import subprocess, tempfile, sys
with tempfile.TemporaryDirectory() as folder:
    sys.exit(subprocess.call(["bash", sys.argv[1], folder]))' "$0"
fi
cd "$1"
export GITHUB_REF_NAME=Dev
export GIT_CONFIG_GLOBAL=/dev/null
export GIT_CONFIG_NOSYSTEM=1
export PATH="$PWD:$PATH"
cat > gh <<'STUB'
#!/usr/bin/env bash
case "$1" in
    api) echo 0.1.45-beta ;;
    workflow) echo "$*" >> ../dispatch ;;
    *) exit 1 ;;
esac
STUB
chmod +x gh
git init -q -b Dev upstream
cd upstream
git config user.name Test
git config user.email test@example.com
properties=composeApp/Configuration/DesktopVersion.properties
mkdir -p .github/workflows composeApp/Configuration
printf 'VERSION_NAME=0.1.44-beta\nVERSION_CODE=44\n' > "$properties"
echo original > .github/workflows/desktop-release.yml
echo original > app
git add .
git commit -qm base
git clone -q --bare . ../origin
echo upstream > .github/workflows/desktop-release.yml
echo upstream > .github/workflows/mobile.yml
git add .
git commit -qm workflows
for scenario in conflict stale valid fork; do
    git switch -q --detach HEAD
    code=45
    if [[ $scenario == conflict ]]; then echo upstream > app; fi
    if [[ $scenario == stale ]]; then code=44; fi
    printf 'VERSION_NAME=0.1.45-beta\nVERSION_CODE=%s\n' "$code" > "$properties"
    git commit -qam "$scenario"
    git tag -f 0.1.45-beta
    git clone -q --bare ../origin "../$scenario.git"
    git clone -q "../$scenario.git" "../$scenario"
    (
        cd "../$scenario"
        git config "url.$PWD/../upstream.insteadOf" https://github.com/NuvioMedia/NuvioDesktop.git
        if [[ $scenario == fork ]]; then
            printf 'VERSION_NAME=0.1.44-beta.sg.45\nVERSION_CODE=45\n' > "$properties"
        fi
        echo streamgram > app
        echo fork > .github/workflows/desktop-release.yml
        git -c user.name=Test -c user.email=test@example.com commit -qam fork
        if [[ $scenario != valid && $scenario != fork ]]; then
            if bash "$script"; then exit 1; fi
            [[ ! -e ../dispatch && -z $(git ls-remote origin 'refs/tags/*') ]]
            exit 0
        fi
        bash "$script"
        bash "$script"
        if [[ $scenario == fork ]]; then grep -qx VERSION_CODE=46 "$properties"; fi
        tag=streamgram-desktop-v0.1.45-beta
        [[ $(cat ../dispatch) == "workflow run desktop-release.yml --ref $tag -f mode=publish -f target=all -f bundle_credentials=true" ]]
        [[ $(cat app) == streamgram && $(cat .github/workflows/desktop-release.yml) == fork ]]
        [[ ! -e .github/workflows/mobile.yml ]]
        [[ $(git --git-dir="../$scenario.git" rev-parse "$tag") == "$(git rev-parse HEAD)" ]]
        [[ $(git --git-dir="../$scenario.git" rev-parse Dev) == "$(git rev-parse HEAD)" ]]
    )
    git switch -q Dev
done
