"""Find an asset in either a downloaded cache or a named artwork library."""
from pathlib import Path


def existing_png(root, asset, index):
    if asset not in index['urls']:
        return None
    root = Path(root)
    hashed = root / asset[:2] / (asset + '.png')
    named = index.get('paths', {}).get(asset)
    candidates = (hashed, root / named) if named else (hashed,)
    for path in candidates:
        if path.is_file() and path.resolve().is_relative_to(root.resolve()):
            return path
    return None
