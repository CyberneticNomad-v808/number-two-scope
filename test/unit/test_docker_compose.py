"""Unit tests validating Docker Compose files and .env.example."""

import re
from pathlib import Path

import yaml


REPO_ROOT = Path(__file__).resolve().parents[2]
COMPOSE_FILES = sorted(REPO_ROOT.glob('docker-compose*.yml'))
ENV_EXAMPLE = REPO_ROOT / '.env.example'

# Matches ${VAR:-fallback}, ${VAR-fallback}, ${VAR:?err}, ${VAR:+alt}, etc.
# while ignoring $$ container-shell expansions (e.g. $${VAR:-default}).
FALLBACK_RE = re.compile(r'(?<!\$)\$\{[A-Za-z_][A-Za-z0-9_]*[:\-?+][^\}]*\}')
VAR_REF_RE = re.compile(r'(?<!\$)\$\{([A-Za-z_][A-Za-z0-9_]*)\}')


def test_compose_files_exist() -> None:
    """At least docker-compose.yml must be present."""
    names = {p.name for p in COMPOSE_FILES}
    assert 'docker-compose.yml' in names


def test_compose_files_valid_yaml() -> None:
    """All compose files parse cleanly as YAML mappings."""
    for path in COMPOSE_FILES:
        data = yaml.safe_load(path.read_text(encoding='utf-8'))
        assert isinstance(data, dict), (
            path.name + ' did not parse as a YAML mapping'
        )
        assert 'services' in data, (
            path.name + " is missing top-level 'services'"
        )


def test_no_yaml_merge_keys_or_anchors_in_compose() -> None:
    """Compose files must not use YAML merge keys (<<:) or anchors (&...)."""
    for path in COMPOSE_FILES:
        text = path.read_text(encoding='utf-8')
        for lineno, line in enumerate(text.splitlines(), start=1):
            stripped = line.lstrip()
            if stripped.startswith('#'):
                continue
            assert '<<' not in line, (
                path.name + ':' + str(lineno)
                + " contains YAML merge key '<<': " + line
            )
        events = list(yaml.parse(text))
        for event in events:
            if hasattr(event, 'anchor') and event.anchor:
                assert not event.anchor, (
                    path.name + ' contains YAML anchor &' + str(event.anchor)
                )
            assert not isinstance(event, yaml.AliasEvent), (
                path.name + ' contains YAML alias *' + str(
                    getattr(event, 'anchor', '')
                )
            )


def test_no_env_fallbacks_in_compose() -> None:
    """Compose files must not use ${VAR:-fallback} or ${VAR-fallback}."""
    for path in COMPOSE_FILES:
        text = path.read_text(encoding='utf-8')
        for lineno, line in enumerate(text.splitlines(), start=1):
            stripped = line.lstrip()
            if stripped.startswith('#'):
                continue
            match = FALLBACK_RE.search(line)
            assert match is None, (
                path.name + ':' + str(lineno)
                + " contains env fallback '" + match.group(0) + "': " + line
            )


def test_env_example_documents_all_compose_vars() -> None:
    """Every ${VAR} referenced in compose files is in .env.example."""
    assert ENV_EXAMPLE.exists(), '.env.example is missing'
    env_keys = set()
    for line in ENV_EXAMPLE.read_text(encoding='utf-8').splitlines():
        stripped = line.strip()
        if not stripped or stripped.startswith('#'):
            continue
        if '=' in stripped:
            env_keys.add(stripped.split('=', 1)[0].strip())

    referenced_vars = set()
    for path in COMPOSE_FILES:
        text = path.read_text(encoding='utf-8')
        for line in text.splitlines():
            if line.lstrip().startswith('#'):
                continue
            referenced_vars.update(VAR_REF_RE.findall(line))

    missing = sorted(referenced_vars - env_keys)
    assert not missing, (
        '.env.example is missing compose vars: ' + ', '.join(missing)
    )
