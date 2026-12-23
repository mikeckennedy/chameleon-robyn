#!/usr/bin/env python3
"""Build the docs and mirror the static site into the committed repo-root docs/ folder.

Runs the latest Great Docs release through `uvx`, with this project installed alongside it so
`dynamic: true` can import chameleon_robyn (that import is what produces llms-full.txt and the
one-line summaries in llms.txt; without it Great Docs silently falls back to static analysis).
The docs sources (great-docs.yml, user_guide/, skills/) live in docs-source/, and the build output
in docs-source/_site/ is ephemeral. The server serves the committed docs/ folder via nginx alias at
https://mkennedy.codes/docs/chameleon-robyn/.

Run it with a GitHub token. Without one the anonymous API rate limit can silently cost the site
its changelog page or version badge::

    GH_TOKEN=$(gh auth token) python3 scripts/build_docs.py
"""

from __future__ import annotations

import shutil
import subprocess
import sys
from pathlib import Path

_SCRIPTS = Path(__file__).resolve().parent
REPO_ROOT = _SCRIPTS.parent  # pyproject.toml lives at the git root
SITE = REPO_ROOT / 'docs-source' / '_site'
DEST = REPO_ROOT / 'docs'

# Files whose absence means the build quietly degraded (import failure, skill misconfig, ...).
REQUIRED_OUTPUTS = (
    'llms.txt',
    'llms-full.txt',
    'skill.md',
    '.well-known/agent-skills/chameleon-robyn/SKILL.md',
    '.well-known/agent-skills/index.json',
    'sitemap.xml',
    'robots.txt',
    'changelog.html',  # missing when the GitHub API rate limit is hit; see the docstring
)


def main() -> int:
    if shutil.which('uvx') is None:
        print('uvx not found on PATH; install uv (https://docs.astral.sh/uv/)', file=sys.stderr)
        return 1

    # Python 3.14 whatever runs this script: Robyn has no 3.15 wheel, so there uv builds an old Robyn
    # from source, which fails.
    cmd = [
        'uvx',
        '--python',
        '3.14',
        '--from',
        'great-docs@latest',
        '--with-editable',
        str(REPO_ROOT),
        'great-docs',
        'build',
        '--config',
        'docs-source/great-docs.yml',
    ]
    if subprocess.run(cmd, cwd=REPO_ROOT).returncode != 0:
        return 1
    if not SITE.is_dir():
        print(f'build output missing: {SITE}', file=sys.stderr)
        return 1

    missing = [name for name in REQUIRED_OUTPUTS if not (SITE / name).is_file()]
    if missing:
        print('build completed but these outputs are missing: ' + ', '.join(missing), file=sys.stderr)
        print('llms-full.txt missing usually means Great Docs could not import chameleon_robyn.', file=sys.stderr)
        return 1

    skill_src = (REPO_ROOT / 'docs-source' / 'skills' / 'chameleon-robyn' / 'SKILL.md').read_text(encoding='utf-8')
    if (SITE / 'skill.md').read_text(encoding='utf-8') != skill_src:
        print('skill.md in the site does not match docs-source/skills/chameleon-robyn/SKILL.md', file=sys.stderr)
        return 1

    if DEST.exists():
        shutil.rmtree(DEST)
    shutil.copytree(SITE, DEST)
    print(f'Mirrored -> {DEST} ({sum(1 for p in DEST.rglob("*") if p.is_file())} files)')
    return 0


if __name__ == '__main__':
    raise SystemExit(main())
