#!/usr/bin/env bash
# Run in a disposable Actions checkout. Never execute code from the merge here.
set -euo pipefail

upstream=NuvioMedia/NuvioDesktop
properties=composeApp/Configuration/DesktopVersion.properties
version=$(gh api "repos/$upstream/releases/latest" --jq .tag_name)
if [[ ! $version =~ ^[0-9]+\.[0-9]+\.[0-9]+(-[0-9A-Za-z.-]+)?$ ]]; then
    echo "::error::Unexpected upstream desktop release tag"
    exit 1
fi

tag=streamgram-desktop-v$version
git fetch --no-tags "https://github.com/$upstream.git" "refs/tags/$version"
source_commit=$(git rev-parse 'FETCH_HEAD^{commit}')
if git merge-base --is-ancestor "$source_commit" HEAD; then
    echo "Already includes Nuvio Desktop $version ($source_commit)."
    exit 0
fi
if git show-ref --verify --quiet "refs/tags/$tag"; then
    echo "::error::Fork tag $tag already exists for different history."
    exit 1
fi

old_code=$(sed -n 's/^VERSION_CODE=//p' "$properties")
git config user.name 'github-actions[bot]'
git config user.email '41898282+github-actions[bot]@users.noreply.github.com'
if ! git merge --no-ff --no-commit "$source_commit"; then
    # The fork replaces the desktop workflow and removes mobile workflows.
    git rev-parse --verify MERGE_HEAD >/dev/null
fi
git restore --source=HEAD --staged --worktree -- .github/workflows
if [[ -n $(git ls-files -u) ]]; then
    git diff --name-only --diff-filter=U
    echo "::error::Resolve the upstream $version merge manually before releasing."
    exit 1
fi

new_code=$(sed -n 's/^VERSION_CODE=//p' "$properties")
if [[ $(sed -n 's/^VERSION_NAME=//p' "$properties") != "$version" ||
      ! $old_code =~ ^[0-9]+$ || ! $new_code =~ ^[0-9]+$ ]] ||
      (( 10#$new_code <= 10#$old_code )); then
    echo "::error::Expected VERSION_NAME=$version and an increased VERSION_CODE."
    exit 1
fi

git commit -m "Merge Nuvio Desktop $version for StreamGram"
git push --atomic origin "HEAD:refs/heads/$GITHUB_REF_NAME" "HEAD:refs/tags/$tag"

# GITHUB_TOKEN pushes do not trigger the tag workflow. Dispatch at the exact tag.
if ! gh workflow run desktop-release.yml --ref "$tag" -f mode=publish -f target=all; then
    echo "::error::Tag pushed. Retry with gh workflow run desktop-release.yml --ref $tag -f mode=publish -f target=all"
    exit 1
fi
