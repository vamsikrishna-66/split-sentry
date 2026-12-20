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
