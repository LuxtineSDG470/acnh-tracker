"""Shared download and name-matching helpers for legacy artwork maintenance.

These tools prepare reviewed staging artifacts only; runtime artwork
synchronization and authoritative workbook import use their own pipelines.
"""
import io
import re
import time
import unicodedata
from urllib.parse import urlsplit
from urllib.request import Request, urlopen


def key(name):
    name = unicodedata.normalize('NFKC', name).casefold().replace('’', "'")
    name = re.sub(r'\s+[x×]\s*\d+$', '', name)
    return ' '.join(name.split())


def download(url, max_bytes, hosts):
    def allowed(value):
        p = urlsplit(value)
        return p.scheme == 'https' and p.hostname in hosts and not p.username and not p.password
    if not allowed(url):
        raise ValueError(f'Unexpected download URL: {url}')
    for attempt in range(4):
        try:
            request = Request(url, headers={'User-Agent':'ACNH-Tracker-catalog-maintainer/1.0'})
            with urlopen(request, timeout=35) as response:
                if not allowed(response.geturl()):
                    raise ValueError('Unexpected download redirect')
                content = response.read(max_bytes + 1)
                if not content or len(content) > max_bytes:
                    raise ValueError(f'Invalid download size: {url}')
                return content
        except (OSError, TimeoutError):
            if attempt == 3:
                raise
            time.sleep(2**attempt)


def get_artwork(url, hosts=None):
    from PIL import Image
    data = download(url, 2_000_000, hosts if hosts is not None else {'acnhcdn.com', 'www.acnhcdn.com'})
    with Image.open(io.BytesIO(data)) as image:
        if image.width * image.height > 4_000_000:
            raise ValueError(f'Oversized artwork: {url}')
        image.load()
        image = image.convert('RGBA')
        image.thumbnail((256, 256), Image.Resampling.LANCZOS)
        if not image.getbbox():
            raise ValueError(f'Blank artwork: {url}')
        output = io.BytesIO()
        image.save(output, format='PNG', optimize=True)
        return output.getvalue()
