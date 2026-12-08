"""Evidence-bound review of genuine/counterfeit artwork, not a catalog mutation."""
from collections import Counter
import hashlib
import json
from pathlib import Path
import re

LEDGER = Path(__file__).with_name('artwork_authenticity_ledger.json')


def pair_signature(pair):
    value = {k: pair[k] for k in ('name', 'style', 'genuine', 'counterfeit')}
    return hashlib.sha256(json.dumps(value, sort_keys=True, separators=(',', ':'),
                                     ensure_ascii=False).encode('utf-8')).hexdigest()


def review_authenticity_pairs(report, ledger=None):
    if ledger is None:
        ledger = json.loads(LEDGER.read_text(encoding='utf-8'))
    if ledger.get('schema') != 1 or not ledger.get('references') or not all(
            isinstance(url, str) and url.startswith('https://') for url in ledger['references']):
        raise ValueError('Invalid authenticity review ledger')
    index = {}
    signatures = set()
    for record in ledger['records']:
        key = (record['name'], record['style'])
        sig = record['signature']
        if (key in index or sig in signatures or not re.fullmatch(r'[a-f0-9]{64}', sig)
                or record['status'] not in ('confirmed', 'inconclusive', 'correction_required')
                or not record['evidence'].strip() or not record.get('preview')):
            raise ValueError('Invalid or duplicate authenticity review record')
        index[key] = record
        signatures.add(sig)
    counts = Counter()
    used = set()
    for pair in report['authenticity_pairs']:
        key = (pair['name'], pair['style'])
        record = index.get(key)
        if record and pair['genuine'] and pair['counterfeit'] and record['signature'] == pair_signature(pair):
            pair['visual_review'] = {k: record[k] for k in ('status', 'evidence', 'preview')}
            pair['visual_review']['references'] = ledger['references']
            if 'followup' in record:
                pair['visual_review']['followup'] = record['followup']
            if 'native_followup' in record:
                pair['visual_review']['native_followup'] = record['native_followup']
            used.add(key)
        else:
            pair['visual_review'] = {'status': 'pending', 'evidence': 'Missing or changed pair evidence'}
        counts[pair['visual_review']['status']] += 1
    report['authenticity_visual_review_summary'] = dict(sorted(counts.items()))
    report['stale_authenticity_reviews'] = [
        {'name': name, 'style': style} for name, style in sorted(index.keys()-used)]
    report['authenticity_visual_review_complete'] = bool(report['authenticity_pairs']) and (
        counts['confirmed'] == len(report['authenticity_pairs']) and not report['stale_authenticity_reviews'])
    return report
