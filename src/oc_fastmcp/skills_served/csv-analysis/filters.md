# Filter reference

A filter (`where`) is a JSON list of conditions, and every condition must hold (AND).
There is no OR: for alternatives on one column, use `in`.

| op | value | Meaning |
|---|---|---|
| `eq`, `ne` | scalar | equal / not equal (text comparisons ignore case) |
| `lt`, `le`, `gt`, `ge` | number or date | ordered comparison |
| `contains`, `startswith` | text | substring / prefix, ignoring case |
| `in` | list | the value is one of the list |
| `is_null`, `not_null` | (omit) | the cell is empty / not empty |

Values are coerced to the column's type, so `"50000"` works for an `int` column and
`"2024-01-01"` for a `date` column.

## Examples
- Finance staff in London:
  `[{"column": "department", "op": "eq", "value": "Finance"}, {"column": "city", "op": "eq", "value": "London"}]`
- Salaries of at least 60k: `[{"column": "salary", "op": "ge", "value": 60000}]`
- Two regions: `[{"column": "region", "op": "in", "value": ["East", "North"]}]`
- Hired since 2024: `[{"column": "hired", "op": "ge", "value": "2024-01-01"}]`
- No city recorded: `[{"column": "city", "op": "is_null"}]`

## On the command line
`fastmcp call` takes the filter as JSON:
`uv run fastmcp call src/oc_fastmcp/servers/csv_server.py count dataset=people 'where=[{"column":"salary","op":"ge","value":60000}]'`
