---
name: csv-analysis
description: Answer questions about the project's CSV datasets (people, sales) with the csv MCP server's tools. Use when asked to count, filter, rank, group, compare or summarise rows of a CSV dataset.
---

# CSV analysis with the csv MCP server

The `csv` server (`oc_fastmcp.servers.csv_server`) answers questions about small CSV datasets.
Tool names below are bare. Through a gateway they carry the gateway's prefix, e.g. `csv_count`
on `oc_fastmcp.servers.gateway`. Use whichever name the host lists.

## Start every task the same way
1. `list_datasets` gives the dataset names, row counts and columns.
2. `describe(dataset=...)` gives each column's inferred type (`int`, `float`, `bool`, `date`,
   `str`) and its null count. Check types before filtering or aggregating.
3. For a first look at a dataset, `profile_dataset(dataset=...)` returns stats for every
   column plus sample rows in one call.

## Pick the smallest tool that answers the question
| Question | Tool |
|---|---|
| How many rows match? | `count(dataset, where)` |
| Show me the rows | `filter_rows(dataset, where, columns, limit)` |
| Stats for one column | `column_stats(dataset, column, where)` |
| Breakdown by a column | `group_by(dataset, by, agg, column, where)`, where `agg` is one of count, sum, mean, median, min, max |
| Compare a number across groups | `compare_groups(dataset, by, column)` |
| Largest / smallest | `top_n(dataset, column, n, ascending, where)` |
| Text lookup | `search_by_name(dataset, query, column, mode)`, where `mode` is contains, exact or regex |
| Lookup plus stats | `find_and_summarise(dataset, query, column, mode)` |

The single tools compose. The workflow tools (`profile_dataset`, `find_and_summarise`,
`compare_groups`) do a common multi-step job in one call, so prefer them when they fit.

## Filters
`where` is a list of conditions that must all hold:
`[{"column": "department", "op": "eq", "value": "Finance"}]`. See `filters.md` for every op
and examples.

## Answering
- Quote the numbers the tools returned and name the calls that produced them.
- `filter_rows` and `search_by_name` return at most `limit` rows (default 20), but `total` is
  the full match count. Use `count` when only the number matters.
- An unknown dataset, column or op comes back as a tool error naming the problem. Fix the
  argument rather than retrying unchanged.
