"""Conservative one-to-one move candidates derived from retained source, not review decisions."""

from collections import Counter, defaultdict
from hashlib import blake2b


def line_sample(content):
    # Stable bottom-k sample bounds matching cost even for large generated files.
    lines = {line.strip() for line in content.splitlines() if line.strip()}
    return frozenset(sorted(blake2b(line, digest_size=8).digest() for line in lines)[:96])


def similar_pairs(old_samples, new_samples):
    """Use uncommon anchors; require a single eligible match in both directions."""
    anchors = defaultdict(list)
    for key, sample in new_samples.items():
        for token in sample:
            anchors[token].append(key)
    candidates = defaultdict(list)
    incoming = Counter()
    for key, sample in old_samples.items():
        nearby = {p for token in sample if len(anchors[token]) <= 16 for p in anchors[token]}
        for candidate in nearby:
            other = new_samples[candidate]
            shared = len(sample & other)
            if shared >= 3 and shared >= 0.75 * max(len(sample), len(other)):
                candidates[key].append(candidate)
                incoming[candidate] += 1
    return {
        key: options[0]
        for key, options in candidates.items()
        if len(options) == 1 and incoming[options[0]] == 1
    }


def file_moves(base, target):
    missing = set(base.files) - set(target.files)
    added = set(target.files) - set(base.files)
    old_hashes = Counter(base.files.values())
    new_hashes = Counter(target.files.values())
    by_hash = {target.files[p]: p for p in added if target.files[p]}
    pairs = {}
    for path in sorted(missing):
        value = base.files[path]
        if value in by_hash and old_hashes[value] == new_hashes[value] == 1:
            pairs[path] = (by_hash[value], "identical bytes")

    old = {p: base.samples[p] for p in missing - pairs.keys() if p in base.samples}
    used = {p for p, _ in pairs.values()}
    new = {p: target.samples[p] for p in added - used if p in target.samples}
    for path, other in similar_pairs(old, new).items():
        if old_hashes[base.files[path]] == new_hashes[target.files[other]] == 1:
            pairs[path] = (other, "unique similar source")
    return [{"base": p, "target": q, "basis": basis} for p, (q, basis) in sorted(pairs.items())]


def symbol_moves(base, target, files):
    """Prefer matching declarations in a paired file, then a unique name-neutral AST."""
    missing = base.groups.keys() - target.groups.keys()
    added = target.groups.keys() - base.groups.keys()
    paths = {m["base"]: m["target"] for m in files}
    pairs = {}
    for key in missing:
        other = (paths.get(key[0]), *key[1:])
        if other in added and len(base.groups[key]) == len(target.groups[other]) == 1:
            pairs[key] = (other, "same declaration in paired file")

    def shapes(inv):
        index = defaultdict(list)
        for key, entities in inv.groups.items():
            for entity in entities:
                if entity["shape"]:
                    index[key[1], entity["shape"]].append(key)
        return index

    old, new = shapes(base), shapes(target)
    used = {other for other, _ in pairs.values()}
    for shape, keys in old.items():
        others = new.get(shape, [])
        if len(keys) == len(others) == 1:
            key, other = keys[0], others[0]
            if (
                key in missing
                and other in added
                and key not in pairs
                and other not in used
                and len(base.groups[key]) == len(target.groups[other]) == 1
            ):
                pairs[key] = (other, "unique declaration AST excluding its name")
                used.add(other)

    def statement_samples(inv, keys):
        result = {}
        for key in keys:
            entities = inv.groups[key]
            if len(entities) == 1 and len(entities[0]["statements"]) >= 3:
                entity = entities[0]
                result[key] = {(key[1], entity["signature"], stmt) for stmt in entity["statements"]}
        return result

    for key, other in similar_pairs(
        statement_samples(base, missing - pairs.keys()), statement_samples(target, added - used)
    ).items():
        pairs[key] = (other, "unique similar declaration with matching signature")
    return pairs
