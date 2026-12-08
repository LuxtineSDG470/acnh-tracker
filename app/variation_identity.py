"""Stable variation identities, independent of display labels and image assets.

The first label is an immutable compatibility anchor for the historical hash.
Source IDs are scoped to the original base key. Never infer identity from art.
"""
from copy import deepcopy
from functools import lru_cache
import json
from pathlib import Path

CATEGORIES = frozenset(('gyroid','photos','fencing','furniture','clothing','goods'))
BUNDLE = Path(__file__).resolve().parent.parent / 'bundle'
DIRECTORY = 'variation-identities'


def validate(registry):
    """Reject ambiguous historical labels and duplicate source identities."""
    seen_sources = set()
    if set(registry) != CATEGORIES:
        raise ValueError('Incomplete variation identity categories')
    for category, items in registry.items():
        for name, rows in items.items():
            reserved = set()
            for row in rows:
                sources, anchor, label, aliases = row
                if (not isinstance(sources, list) or not sources
                        or not isinstance(aliases, list)
                        or any(not isinstance(s, str) or not s.strip() for s in sources)
                        or not isinstance(anchor, str) or not anchor.strip()
                        or (label is not None and (not isinstance(label, str) or not label.strip()))
                        or any(not isinstance(s, str) or not s.strip() for s in aliases)):
                    raise ValueError(f'Invalid variation identity: {category}/{name}')
                if len(set(sources)) != len(sources) or seen_sources.intersection(sources):
                    raise ValueError(f'Duplicate variation source ID: {category}/{name}')
                seen_sources.update(sources)
                labels = {anchor, *aliases}
                if label is not None:
                    labels.add(label)
                if reserved.intersection(labels):
                    raise ValueError(f'Ambiguous variation label or alias: {category}/{name}')
                reserved.update(labels)
    return registry


def load(bundle=BUNDLE):
    return validate({cat: json.loads((bundle/DIRECTORY/(cat+'.json')).read_text(encoding='utf-8'))
                     for cat in sorted(CATEGORIES)})


@lru_cache(maxsize=1)
def registry():
    return load()


def records(category, name):
    if category not in CATEGORIES:
        return ()
    return registry()[category].get(name, ())


def labels(entries):
    return {entry['variant'] for entry in entries
            if isinstance(entry.get('variant'), str) and entry['variant'].strip()}


def validate_catalog(registry_data, art):
    """Verify all and only currently trackable labels are registered."""
    validate(registry_data)
    count = 0
    for category in CATEGORIES:
        items = art['items'].get(category, {})
        for name in set(items) | set(registry_data[category]):
            expected = labels(items.get(name, ()))
            if len(expected) < 2:
                expected = set()
            actual = {row[2] for row in registry_data[category].get(name, ()) if row[2] is not None}
            if actual != expected:
                raise ValueError(f'Variation catalog/identity mismatch: {category}/{name}')
            count += len(actual)
    return count


def reconcile(previous, incoming, reassignments=None):
    """Reconcile exact workbook row identities, never names or artwork hashes.

    incoming: {(category, immutable_name): {source_id: label}}.
    A removed row is retained with a null current label. Mixed additions and
    removals on one item require review because they may be source-ID changes.
    An explicit reassignment is scoped to the same base item and requires reason.
    """
    validate(previous)
    result = deepcopy(previous)
    source_index = {}
    for cat, items in result.items():
        for name, rows in items.items():
            for row in rows:
                for source in row[0]:
                    source_index[source] = ((cat, name), row)
    current = {}
    for key, mapping in incoming.items():
        if key[0] not in CATEGORIES or len(set(mapping.values())) != len(mapping):
            raise ValueError(f'Ambiguous incoming variations: {key}')
        for source, label in mapping.items():
            if not source or not label or source in current:
                raise ValueError(f'Duplicate or missing variation source ID: {key}')
            current[source] = (key, label)
    for old, decision in (reassignments or {}).items():
        new, reason = decision.get('new_id'), decision.get('reason')
        if (old not in source_index or new not in current or new in source_index
                or old in current or not isinstance(reason, str) or not reason.strip()):
            raise ValueError(f'Invalid reviewed source reassignment: {old}')
        key, row = source_index[old]
        if row[0][-1] != old or current[new][0] != key:
            raise ValueError(f'Source reassignment crosses identities: {old}')
        row[0].append(new)
        source_index[new] = (key, row)
    for cat, items in result.items():
        for name, rows in items.items():
            key = (cat, name)
            mapping = incoming.get(key, {})
            removed = {row[0][-1] for row in rows if row[2] is not None and row[0][-1] not in mapping}
            added = set(mapping) - source_index.keys()
            if removed and added:
                raise ValueError(f'Unresolved variation additions and removals: {cat}/{name}')
            for row in rows:
                source = row[0][-1]
                new_label = mapping.get(source)
                if row[2] is not None and row[2] != new_label and row[2] not in row[3]:
                    row[3].append(row[2])
                row[2] = new_label
    for source, (key, label) in current.items():
        if source in source_index:
            previous_key, row = source_index[source]
            if previous_key != key or row[0][-1] != source:
                raise ValueError(f'Source ID reused or moved across base items: {source}')
        else:
            cat, name = key
            result[cat].setdefault(name, []).append([[source], label, label, []])
    return validate(result)
