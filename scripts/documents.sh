# Which files are only documents, so a change to them needs no full CI run and no new image.
# If in doubt, leave a file out. Not here on purpose: LICENSE and licenses/ (they are in the image),
# AGENTS.md and CLAUDE.md (rules for coding agents), and documents next to code.
# .github/workflows/publish.yml has the same list, and a test compares them.
# shellcheck shell=bash
documents=(
  'docs/**'
  'README.md'
  'CHANGELOG.md'
  'SECURITY.md'
  '.github/ISSUE_TEMPLATE/**'
  '.github/pull_request_template.md'
)
everything_else=(. "${documents[@]/#/:(exclude,glob)}")

only_documents() { # old new ; false too if git can't tell
  git diff --quiet --no-ext-diff "$1" "$2" -- "${everything_else[@]}"
}

newest_with_image() { # commit ; it, or the newest one before it that changed more than documents
  git log -1 --format=%H "$1" -- "${everything_else[@]}"
}
