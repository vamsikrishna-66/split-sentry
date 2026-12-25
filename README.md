# Split Sentry

A speech classifier can appear to generalize when two files are actually excerpts of the same recording. Even grouping by speaker misses clips shared by different speakers. Split Sentry follows both kinds of links across a JSON Lines dataset.

## Try it

Use Python 3.10+ from this directory. No dependencies.

```sh
python -m unittest
python sentry.py sample.jsonl --keys speaker clip  # exits 1 for overlap
python sentry.py sample.jsonl --keys speaker clip --write clean.jsonl
python sentry.py clean.jsonl --keys speaker clip
```

Each line needs a unique string id, a string split and optional string identifiers. Keys match exactly within their own column. Missing, null and empty values are skipped. Each requested key must occur with a value. Exit 0 means clean or written, 1 means overlap in audit mode and 2 means invalid input or file error.

## Reading the report

Each link lists two row IDs and the field joining them. In the sample a and b share a speaker, b and c share a clip, and c and d share another speaker. All four must stay together. A union-find tracks connected groups in memory and retains just enough links to explain each group.

Keeping each group's largest split minimizes moved rows when there are no balance constraints. Ties use alphabetical order. The sample moves a and b to test, leaving five test rows and one training row. Inspect projected sizes before writing. The writer refuses to empty a split or overwrite an existing file. It preserves input order.

Use before training. Moving previously trained examples into evaluation requires retraining from scratch. This checks known identities only and does not guarantee label balance or detect similar content with different IDs.

## Keep the evaluation set the same size

Use `--keep-sizes` before training when exactly two splits must retain their original row counts. The default behavior remains unchanged.

```sh
python sentry.py balanced.jsonl --keys speaker clip --keep-sizes  # audit exits 1
python sentry.py balanced.jsonl --keys speaker clip --keep-sizes --write repaired.jsonl
python sentry.py repaired.jsonl --keys speaker clip --keep-sizes  # clean, exits 0
```

Rows a and b share a speaker. Rows b and c share a recording. Moving c into training removes the overlap but leaves only two test examples. The planner also moves d into test to keep three examples on each side. The report separates the original conflicts from previously clean groups moved for balance under `rebalanced`. Check `moves` for the full ID-to-destination mapping.

The original sample.jsonl has a four-row group and two three-row splits. No valid assignment exists. With this flag, an infeasible plan exits 2 before creating any output. Never split a linked group to fill a quota.

The planner tracks the lowest move count for each reachable size of the smaller split, assigning each multi-row group as a unit. Singleton rows fill remaining capacity with the fewest additional moves. With G multi-row groups and S rows in the smaller split, the search can use O(G × S) time and memory in addition to the initial audit. Prefer the default audit for very large datasets.

Exact counts do not preserve label distributions or the identities of held-out records. Retrain from scratch after changing membership. The tests compare feasible plans and impossible cases against exhaustive enumeration on 300 seeded eight-row datasets.
