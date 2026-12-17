"""Read a JSON record from a research archive and resolve shared evidence."""

import argparse
from hashlib import sha256
import json
from pathlib import Path
from zipfile import ZipFile


def resolve(archive, value, active=()):
    if isinstance(value, list):
        return [resolve(archive, item, active) for item in value]
    if not isinstance(value, dict):
        return value
    if set(value) == {'$tamban_ref', 'sha256'}:
        path, digest = value['$tamban_ref'], value['sha256']
        if (not isinstance(digest, str) or len(digest) != 64
                or path != f'shared/evidence/{digest}.json' or path in active):
            raise ValueError(f'Invalid shared evidence reference {path!r}')
        raw = archive.read(path)
        if sha256(raw).hexdigest() != digest:
            raise ValueError(f'Shared evidence hash mismatch for {path!r}')
        return resolve(archive, json.loads(raw), (*active, path))
    return {key: resolve(archive, item, active) for key, item in value.items()}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('archive', type=Path)
    parser.add_argument('member')
    arguments = parser.parse_args()
    with ZipFile(arguments.archive) as archive:
        record = json.loads(archive.read(arguments.member))
        print(json.dumps(resolve(archive, record), indent=2))


if __name__ == '__main__':
    main()
