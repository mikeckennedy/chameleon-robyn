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

import re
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


def append_user_guide(site: Path) -> int:
    """Add the user guide, the skill and llms-full.txt to llms.txt; return the number of guide pages.

    Great Docs 0.18.0 lists only the API reference there; the release after it should list the guide too.
    The pages, their order and their titles come from the sidebar it generated. Finding none is an error:
    the sidebar's format has changed.
    """
    llms = site / 'llms.txt'
    text = llms.read_text(encoding='utf-8')
    if '### User Guide' in text:
        print('llms.txt: Great Docs lists the user guide itself now, so append_user_guide() can go')
        return 0
    config = (REPO_ROOT / 'docs-source' / 'great-docs.yml').read_text(encoding='utf-8')
    site_url = re.search(r'(?m)^site_url:\s*["\']?([^"\'\s]+)', config)
    if site_url is None:
        raise SystemExit('llms.txt: great-docs.yml has no site_url, so there is no address to link the guide to')
    base = site_url[1]
    quarto = (REPO_ROOT / 'docs-source' / '_quarto' / 'default' / '_quarto.yml').read_text(encoding='utf-8')
    guide = re.search(r'(?ms)^ *- id: user-guide\n(.*?)(?=^ *- id: |\Z)', quarto)

    pages = 0
    loose: list[str] = []  # pages outside any section, such as the guide's index
    sections: list[str] = []
    section_indent = None
    entry = re.compile(r'^( *)- (?:section: (.+)|text: (.+)\n +href: (user-guide/\S+)\.qmd)$', re.MULTILINE)
    for m in entry.finditer(guide.group(1) if guide else ''):
        indent = len(m[1])
        title = (m[2] or m[3]).strip('"\'')
        if m[2]:
            section_indent = indent
            sections += ['', f'#### {title}', '']
            continue
        inside = section_indent is not None and indent > section_indent
        (sections if inside else loose).append(f'- [{title}]({base}{m[4]}.html)')
        pages += 1
    if pages == 0:
        raise SystemExit('llms.txt: no user guide pages found in the generated _quarto.yml; its format has changed')

    lines = ['### User Guide', *([''] if loose else []), *loose, *sections, '', '### Agent Skill and Full Context', '']
    lines.append(f'- [Agent Skill (SKILL.md)]({base}skill.md): how to use the package, in one page for AI agents')
    lines.append(
        f'- [Full Documentation (llms-full.txt)]({base}llms-full.txt): the API reference and guide in one file'
    )
    llms.write_text(text.rstrip() + '\n\n' + '\n'.join(lines) + '\n', encoding='utf-8')
    return pages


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

    print(f'llms.txt: added {append_user_guide(SITE)} user guide pages')

    if DEST.exists():
        shutil.rmtree(DEST)
    shutil.copytree(SITE, DEST)
    print(f'Mirrored -> {DEST} ({sum(1 for p in DEST.rglob("*") if p.is_file())} files)')
    return 0


if __name__ == '__main__':
    raise SystemExit(main())
