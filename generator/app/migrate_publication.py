"""Seed the versioned publication from verified legacy bytes exactly once."""
from pathlib import Path
import argparse
import shutil
import tempfile

from .publish import validate

ROOT = Path(__file__).resolve().parents[2]
COPY_NAMES = ('editions', 'latest.json', 'archive.json', 'editorial-memory.json',
              'health.json', 'extras.json', 'extras-health.json',
              'hadith.json', 'hadith-health.json')


def bootstrap(site: Path) -> bool:
    """Keep installed-reader data intact and never overwrite an existing v2.

    Validate both before and after the copy. Rename a complete temporary tree
    atomically, so a failed copy cannot look like an initialized publication.
    """
    site = Path(site)
    versioned = site/'v2'
    if versioned.exists():
        if not versioned.is_dir():
            raise ValueError('Versioned publication path is not a directory')
        validate(versioned, _include_versioned=False)
        return False
    validate(site, _include_versioned=False)
    site.mkdir(parents=True, exist_ok=True)
    staging = Path(tempfile.mkdtemp(prefix='.v2-bootstrap-', dir=site))
    try:
        for name in COPY_NAMES:
            source, destination = site/name, staging/name
            if source.is_dir():
                shutil.copytree(source, destination)
            elif source.is_file():
                shutil.copy2(source, destination)
        validate(staging, _include_versioned=False)
        staging.rename(versioned)
        return True
    finally:
        if staging.exists():
            shutil.rmtree(staging)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--site', type=Path, default=ROOT/'site')
    args = parser.parse_args()
    changed = bootstrap(args.site)
    print('Versioned publication initialized from validated legacy bytes.' if changed
          else 'Existing versioned publication retained without changes.')


if __name__ == '__main__':
    main()
