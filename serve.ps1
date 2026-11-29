# Run oc-serve from any folder: .\serve.ps1 up | down | status | logs NAME | fg | config claude
# (see docs/reference/serving_http.md). --project keeps the caller's cwd unchanged.
uv run --project $PSScriptRoot oc-serve @args
exit $LASTEXITCODE
