"""Download the annotation SAM 2.1 checkpoint with a pinned checksum."""
import hashlib
from pathlib import Path
import urllib.request

from src.annotation.sam2 import CHECKPOINT_SHA256, ROOT


def main():
    path = ROOT / 'models/annotation/sam2.1_t.pt'
    if path.is_file() and hashlib.sha256(path.read_bytes()).hexdigest() == CHECKPOINT_SHA256:
        print('SAM 2.1 is already installed and verified.')
        return
    path.parent.mkdir(parents=True, exist_ok=True)
    temporary = path.with_suffix('.download')
    urllib.request.urlretrieve('https://github.com/ultralytics/assets/releases/download/v8.4.0/sam2.1_t.pt', temporary)
    if hashlib.sha256(temporary.read_bytes()).hexdigest() != CHECKPOINT_SHA256:
        raise RuntimeError('Downloaded checkpoint checksum mismatch; previous model preserved.')
    temporary.replace(path)
    print(f'Installed verified SAM 2.1: {path}')


if __name__ == '__main__':
    main()
