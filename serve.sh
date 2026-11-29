#!/usr/bin/env sh
# Run oc-serve from any folder: ./serve.sh up | down | status | logs NAME | fg | config claude
# (see docs/reference/serving_http.md).
exec uv run --project "$(dirname "$0")" oc-serve "$@"
