"""Audit transitive identity leakage in JSONL datasets."""
import argparse
import json
import sys
from collections import Counter, defaultdict
from pathlib import Path


def balanced_targets(groups, original):
    """Minimize moves with fixed binary split sizes, keeping groups intact."""
    if len(original) != 2:
        raise ValueError("--keep-sizes requires exactly two splits")
    small, large = sorted(original, key=lambda s: (original[s], s))
    goal = original[small]
    singles = {small: [], large: []}
    blocks = []
    for group, members in groups.items():
        if len(members) == 1:
            singles[members[0]["split"]].append(group)
        else:
            blocks.append(group)

    if all(all(row["split"] == members[0]["split"] for row in members)
           for members in groups.values()):
        return {g: members[0]["split"] for g, members in groups.items()}

    # Each state records the cheapest assignment for this many small-split
    # rows. A linked path shares earlier decisions between states.
    states = {0: (0, None)}
    remaining = sum(original.values())
    for group in blocks:
        members = groups[group]
        size = len(members)
        remaining -= size
        count = sum(m["split"] == small for m in members)
        new = {}
        for used, (cost, path) in states.items():
            for target, added, moves in (
                (large, 0, count), (small, size, size - count)
            ):
                total = used + added
                if not total <= goal <= total + remaining:
                    continue
                if total not in new or cost + moves < new[total][0]:
                    new[total] = cost + moves, (group, target, path)
        states = new
        if not states:
            raise ValueError(f"cannot preserve split sizes: no grouping fits {goal} rows in {small!r}")

    # Singletons can fill any residual capacity. Keep as many in place as
    # possible, charging one move per row that must cross the boundary.
    available = len(singles[small])
    used = min(states, key=lambda n: (states[n][0] + abs(goal - n - available), n))
    targets = {}
    path = states[used][1]
    while path:
        group, target, path = path
        targets[group] = target
    for i, group in enumerate(singles[small] + singles[large]):
        targets[group] = small if i < goal - used else large
    return targets


def audit(rows, keys, repair=False, *, keep_sizes=False):
    if not keys or set(keys) & {"id", "split"} or len(set(keys)) != len(keys):
        raise ValueError("use distinct identity fields other than id and split")
    parent, owner, edges = {}, {}, []

    def root(x):
        while parent[x] != x:
            parent[x] = parent[parent[x]]
            x = parent[x]
        return x

    for line, row in enumerate(rows, 1):
        if not isinstance(row, dict) or any(
            not isinstance(row.get(k), str) or not row[k].strip()
            for k in ("id", "split")
        ):
            raise ValueError(f"row {line}: expected nonempty string id and split")
        uid = row["id"]
        if uid in parent:
            raise ValueError(f"row {line}: duplicate id {uid}")
        parent[uid] = uid
        for key in keys:
            value = row.get(key)
            if value is None or value == "":
                continue
            if not isinstance(value, str) or not value.strip():
                raise ValueError(f"row {line}: invalid {key}")
            other = owner.setdefault((key, value), uid)
            a, b = root(uid), root(other)
            if a != b:
                parent[a] = b
                edges.append((other, uid, key))

    missing = set(keys) - {k for k, _ in owner}
    if missing:
        raise ValueError(f"no values for {sorted(missing)}")
    groups, links = defaultdict(list), defaultdict(list)
    for row in rows:
        groups[root(row["id"])].append(row)
    for edge in edges:
        links[root(edge[0])].append(edge)

    original = Counter(row["split"] for row in rows)
    targets = balanced_targets(groups, original) if keep_sizes else {}
    conflicts, moves, rebalanced = [], {}, []
    for group, members in groups.items():
        counts = Counter(m["split"] for m in members)
        target = (targets[group] if keep_sizes else
                  min(counts, key=lambda s: (-counts[s], s)))
        if len(counts) > 1:
            conflicts.append(dict(counts=counts, target=target, links=links[group]))
        elif target not in counts:
            rebalanced.append(dict(ids=[m["id"] for m in members], target=target))
        for m in members:
            if m["split"] != target:
                moves[m["id"]] = target
    result = [dict(r, split=moves.get(r["id"], r["split"])) for r in rows]
    remaining = Counter(r["split"] for r in result)
    emptied = sorted({r["split"] for r in rows} - remaining.keys())
    if repair and emptied:
        raise ValueError(f"plan would empty {emptied}")
    report = dict(rows=len(rows), groups=len(groups), conflicts=conflicts,
                  moves=moves, projected=remaining, emptied=emptied)
    if keep_sizes:
        report.update(original=original, rebalanced=rebalanced)
    return report, result


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("dataset", type=Path)
    parser.add_argument("--keys", nargs="+", required=True)
    parser.add_argument("--write", type=Path, help="create a repaired copy")
    parser.add_argument("--keep-sizes", action="store_true",
                        help="preserve both split sizes exactly or fail")
    args = parser.parse_args()
    try:
        with args.dataset.open(encoding="utf8") as f:
            rows = [json.loads(line) for line in f]
        report, result = audit(rows, args.keys, bool(args.write), keep_sizes=args.keep_sizes)
        if args.write:
            with args.write.open("x", encoding="utf8") as out:
                for row in result:
                    print(json.dumps(row, ensure_ascii=False), file=out)
        print(json.dumps(report, indent=2, sort_keys=True))
        return int(bool(report["moves"]) and not args.write)
    except (ValueError, OSError) as error:
        print(error, file=sys.stderr)
        return 2


if __name__ == "__main__":
    sys.exit(main())
