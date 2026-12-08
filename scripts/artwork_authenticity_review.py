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


def validate_pixel_reference(record):
    """Persist only distinct, exact expected matches tied to the reviewed pair."""
    evidence = record.get('pixel_reference_review')
    if evidence is None:
        return
    local = evidence.get('local_pixel_sha256')
    reference = evidence.get('reference_pixel_sha256')
    raw = evidence.get('reference_file_sha256')
    valid_hashes = lambda values: isinstance(values, list) and len(values) == 2 and all(
        isinstance(value, str) and re.fullmatch(r'[a-f0-9]{64}', value) for value in values)
    valid_links = lambda values: isinstance(values, list) and len(values) == 2 and all(
        isinstance(value, str) and value.startswith('https://') for value in values)
    if (record['status'] != 'confirmed' or evidence.get('status') != 'exact_expected'
            or evidence.get('signature') != record['signature']
            or not valid_hashes(local) or not valid_hashes(reference) or not valid_hashes(raw)
            or local != reference or local[0] == local[1]
            or evidence.get('dimensions') != [128, 128]
            or not valid_links(evidence.get('reference_pages'))
            or not valid_links(evidence.get('reference_urls'))
            or not evidence.get('provenance') or not evidence.get('method')
            or not evidence.get('run') or not evidence.get('artifact')):
        raise ValueError('Invalid exact artwork reference evidence')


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
        validate_pixel_reference(record)
        index[key] = record
        signatures.add(sig)
    counts = Counter()
    methods = Counter()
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
            if 'pixel_reference_review' in record:
                pair['visual_review']['pixel_reference_review'] = record['pixel_reference_review']
            if record['status'] == 'confirmed':
                methods['exact_labeled_reference' if 'pixel_reference_review' in record else 'visual_observation'] += 1
            used.add(key)
        else:
            pair['visual_review'] = {'status': 'pending', 'evidence': 'Missing or changed pair evidence'}
        counts[pair['visual_review']['status']] += 1
    report['authenticity_visual_review_summary'] = dict(sorted(counts.items()))
    report['authenticity_confirmation_methods'] = dict(sorted(methods.items()))
    report['stale_authenticity_reviews'] = [
        {'name': name, 'style': style} for name, style in sorted(index.keys()-used)]
    report['authenticity_visual_review_complete'] = bool(report['authenticity_pairs']) and (
        counts['confirmed'] == len(report['authenticity_pairs']) and not report['stale_authenticity_reviews'])
    return report
