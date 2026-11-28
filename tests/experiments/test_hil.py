"""Stage 08 lab: human-in-the-loop tools, driven offline by scripted elicitation handlers.

Every write test runs on a temp copy of data/ and in both protocol eras: "legacy" (handshake,
``ctx.elicit`` pushes the question) and "auto" (2026-07-28, the guard pattern re-runs the tool).
"""

import hashlib
import shutil

import hil_apps
import hil_gate
import hil_server
import hil_write
import pytest
from fastmcp import Client
from fastmcp.cli.apps_dev import _has_ui_resource, _model_from_schema
from fastmcp.exceptions import ToolError
from hil_scripted import CANCEL, DECLINE, ScriptedHandler

from oc_fastmcp.lib import csvtools
from oc_fastmcp.lib.paths import find_repo_root

MODES = ["legacy", "auto"]
FINANCE = [{"column": "department", "op": "eq", "value": "Finance"}]
NEW_PERSON = {
    "name": "Zed Test",
    "department": "Finance",
    "city": "Leeds",
    "salary": 50000,
    "hired": "2024-02-03",
    "active": True,
}


@pytest.fixture
def hil_data(tmp_path, monkeypatch):
    """A scratch copy of the seeded datasets, selected via OC_FASTMCP_DATA_DIR."""
    for src in (find_repo_root() / "data").glob("*.csv"):
        shutil.copyfile(src, tmp_path / src.name)
    monkeypatch.setenv(csvtools.DATA_DIR_ENV, str(tmp_path))
    return tmp_path


def sha(path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


async def call(mode, handler, tool, args):
    async with Client(hil_server.mcp, mode=mode, elicitation_handler=handler) as client:
        return (await client.call_tool(tool, args)).structured_content


# --------------------------------------------------------------------------- writer


def test_writes_refuse_the_seeded_data_folder(monkeypatch):
    monkeypatch.delenv(csvtools.DATA_DIR_ENV, raising=False)
    people = find_repo_root() / "data" / "people.csv"
    before = sha(people)
    with pytest.raises(csvtools.CsvToolsError, match="disabled on the seeded datasets"):
        hil_write.delete_rows("people", FINANCE)
    with pytest.raises(csvtools.CsvToolsError, match="disabled"):
        hil_write.append_row("people", NEW_PERSON)
    assert sha(people) == before


def test_delete_keeps_other_lines_byte_identical(hil_data):
    path = hil_data / "people.csv"
    before = path.read_bytes().splitlines(keepends=True)
    finance = csvtools.count("people", FINANCE)
    assert hil_write.delete_rows("people", FINANCE) == finance
    after = path.read_bytes().splitlines(keepends=True)
    assert after[0] == before[0]
    assert len(after) == len(before) - finance
    assert [line for line in before if b",Finance," not in line] == after
    assert csvtools.count("people", FINANCE) == 0


def test_delete_needs_a_condition(hil_data):
    with pytest.raises(csvtools.CsvToolsError, match="at least one condition"):
        hil_write.delete_rows("people", [])


def test_fingerprint_changes_with_data_and_request(hil_data):
    fp = hil_write.fingerprint("people", FINANCE)
    assert fp == hil_write.fingerprint("people", FINANCE)
    assert fp != hil_write.fingerprint("people", [{"column": "city", "op": "eq", "value": "x"}])
    hil_write.append_row("people", NEW_PERSON)
    assert fp != hil_write.fingerprint("people", FINANCE)


def test_row_model_per_dataset(hil_data):
    assert hil_write.auto_column("people") == "id"
    assert hil_write.auto_column("sales") == "order_id"
    people = hil_write.row_model("people").model_json_schema()
    assert list(people["properties"]) == ["name", "department", "city", "salary", "hired", "active"]
    assert people["properties"]["hired"]["format"] == "date"
    assert "city" not in people["required"]  # has blanks in the data
    sales = hil_write.row_model("sales").model_json_schema()
    assert "order_id" not in sales["properties"] and "person_id" in sales["properties"]


def test_append_assigns_the_next_id_and_validates(hil_data):
    top = csvtools.column_stats("people", "id")["max"]
    stored = hil_write.append_row("people", NEW_PERSON)
    assert stored["id"] == top + 1 and stored["hired"] == "2024-02-03"
    assert (
        (hil_data / "people.csv")
        .read_text()
        .endswith(f"{top + 1},Zed Test,Finance,Leeds,50000,2024-02-03,true\n")
    )
    with pytest.raises(csvtools.CsvToolsError, match="Unknown column"):
        hil_write.append_row("people", {**NEW_PERSON, "bogus": 1})
    with pytest.raises(csvtools.CsvToolsError, match="Invalid row"):
        hil_write.append_row("people", {**NEW_PERSON, "salary": "lots"})


# --------------------------------------------------------------------------- exp 1: delete


@pytest.mark.parametrize("mode", MODES)
async def test_accept_deletes_the_rows(hil_data, mode):
    total, finance = csvtools.count("people"), csvtools.count("people", FINANCE)
    handler = ScriptedHandler(True)
    out = await call(mode, handler, "delete_rows", {"dataset": "people", "where": FINANCE})
    assert out["outcome"] == "done" and out["changed"] == finance
    assert csvtools.count("people", FINANCE) == 0
    assert csvtools.count("people") == total - finance
    assert handler.done and len(handler.calls) == 1


@pytest.mark.parametrize("mode", MODES)
@pytest.mark.parametrize(
    ("answer", "outcome"),
    [(DECLINE, "declined"), (CANCEL, "cancelled"), (False, "rejected")],
)
async def test_decline_cancel_and_no_leave_the_file_unchanged(hil_data, mode, answer, outcome):
    before = sha(hil_data / "people.csv")
    out = await call(
        mode, ScriptedHandler(answer), "delete_rows", {"dataset": "people", "where": FINANCE}
    )
    assert out["outcome"] == outcome and out["changed"] == 0
    assert sha(hil_data / "people.csv") == before


@pytest.mark.parametrize("mode", MODES)
async def test_no_elicitation_means_a_dry_run(hil_data, mode):
    before = sha(hil_data / "people.csv")
    out = await call(mode, None, "delete_rows", {"dataset": "people", "where": FINANCE})
    assert out["outcome"] == "dry_run"
    assert f"Would delete {csvtools.count('people', FINANCE)} of 200 rows" in out["note"]
    assert sha(hil_data / "people.csv") == before


@pytest.mark.parametrize("mode", MODES)
async def test_no_match_never_asks(hil_data, mode):
    handler = ScriptedHandler()
    where = [{"column": "name", "op": "eq", "value": "Nobody"}]
    out = await call(mode, handler, "delete_rows", {"dataset": "people", "where": where})
    assert out["outcome"] == "no_match" and handler.calls == []


@pytest.mark.parametrize("mode", MODES)
async def test_a_change_while_the_user_decides_cancels_the_delete(hil_data, mode):
    def change_then_accept(message, response_type, params):
        hil_write.append_row("people", NEW_PERSON)  # someone else edits the file meanwhile
        return True

    finance = csvtools.count("people", FINANCE)
    out = await call(
        mode,
        ScriptedHandler(change_then_accept),
        "delete_rows",
        {"dataset": "people", "where": FINANCE},
    )
    assert out["outcome"] == "stale"
    assert csvtools.count("people", FINANCE) == finance + 1  # only the concurrent row changed
    assert csvtools.count("people") == 201


@pytest.mark.parametrize("mode", MODES)
async def test_the_prompt_shows_the_count_and_a_titled_bool(hil_data, mode):
    handler = ScriptedHandler(DECLINE)
    await call(mode, handler, "delete_rows", {"dataset": "people", "where": FINANCE})
    (asked,) = handler.calls
    finance = csvtools.count("people", FINANCE)
    assert asked.message.startswith(f"Delete {finance} of 200 rows from people where department")
    assert asked.schema["properties"]["value"]["type"] == "boolean"
    assert asked.schema["properties"]["value"]["title"] == "Delete these rows?"


@pytest.mark.parametrize("mode", MODES)
async def test_delete_without_a_data_dir_is_refused(monkeypatch, mode):
    monkeypatch.delenv(csvtools.DATA_DIR_ENV, raising=False)
    people = find_repo_root() / "data" / "people.csv"
    before = sha(people)
    with pytest.raises(ToolError, match="disabled on the seeded datasets"):
        await call(
            mode, ScriptedHandler(True), "delete_rows", {"dataset": "people", "where": FINANCE}
        )
    assert sha(people) == before


# --------------------------------------------------------------------------- exp 2: column choice


@pytest.mark.parametrize("mode", MODES)
async def test_missing_column_is_asked_as_titled_options(hil_data, mode):
    handler = ScriptedHandler("city")
    out = await call(mode, handler, "search_by_name", {"dataset": "people", "query": "lon"})
    assert out["column"] == "city"
    assert out["total"] == csvtools.search_by_name("people", "lon", "city")["total"]
    options = handler.calls[0].schema["properties"]["value"]["oneOf"]
    assert [o["const"] for o in options] == ["name", "department", "city"]  # text columns only
    assert options[0]["title"].startswith("name (e.g. ")


@pytest.mark.parametrize("mode", MODES)
async def test_declined_column_falls_back_to_name_and_cancel_stops(hil_data, mode):
    out = await call(
        mode, ScriptedHandler(DECLINE), "search_by_name", {"dataset": "people", "query": "an"}
    )
    assert out["column"] == "name"
    with pytest.raises(ToolError, match="cancelled"):
        await call(
            mode, ScriptedHandler(CANCEL), "search_by_name", {"dataset": "people", "query": "an"}
        )


async def test_given_column_never_asks(hil_data):
    handler = ScriptedHandler()
    args = {"dataset": "people", "query": "an", "column": "name"}
    assert (await call("auto", handler, "search_by_name", args))["column"] == "name"
    assert handler.calls == []


# --------------------------------------------------------------------------- exp 3: new-row form


@pytest.mark.parametrize("mode", MODES)
async def test_form_accept_appends_a_row(hil_data, mode):
    handler = ScriptedHandler(dict(NEW_PERSON))
    out = await call(mode, handler, "append_row", {"dataset": "people"})
    assert out["outcome"] == "done" and out["row"]["id"] == 201
    assert csvtools.count("people") == 201
    schema = handler.calls[0].schema
    assert "id" not in schema["properties"]
    assert schema["properties"]["hired"]["format"] == "date"
    assert "(id is assigned automatically)" in handler.calls[0].message


@pytest.mark.parametrize("mode", MODES)
@pytest.mark.parametrize("answer", [DECLINE, CANCEL])
async def test_form_refused_appends_nothing(hil_data, mode, answer):
    before = sha(hil_data / "people.csv")
    out = await call(mode, ScriptedHandler(answer), "append_row", {"dataset": "people"})
    assert out["outcome"] in ("declined", "cancelled")
    assert sha(hil_data / "people.csv") == before


async def test_invalid_form_content_is_stopped_by_the_client(hil_data):
    """The client validates accepted content against the schema, so nothing reaches the file.

    Legacy: the client answers the push with an error, ctx.elicit raises, the tool dry-runs.
    Auto: the client-side round driver raises, and round 2 is never sent.
    """
    before = sha(hil_data / "people.csv")
    bad = {**NEW_PERSON, "salary": "lots"}
    out = await call("legacy", ScriptedHandler(bad), "append_row", {"dataset": "people"})
    assert out["outcome"] == "dry_run" and "not of type 'integer'" in out["note"]
    with pytest.raises(Exception, match="not of type 'integer'"):
        await call("auto", ScriptedHandler(bad), "append_row", {"dataset": "people"})
    assert sha(hil_data / "people.csv") == before


@pytest.mark.parametrize("mode", MODES)
async def test_given_row_is_confirmed_then_appended(hil_data, mode):
    handler = ScriptedHandler(True)
    out = await call(
        mode,
        handler,
        "append_row",
        {
            "dataset": "sales",
            "row": {
                "person_id": 3,
                "date": "2025-06-01",
                "region": "East",
                "product": "Laptop",
                "category": "Hardware",
                "quantity": 1,
                "unit_price": 1199.0,
                "amount": 1199.0,
            },
        },
    )
    assert out["outcome"] == "done" and out["row"]["order_id"] == 1001
    assert handler.calls[0].message.startswith("Append this row to sales?")


async def test_bad_given_row_fails_before_asking(hil_data):
    handler = ScriptedHandler()
    with pytest.raises(ToolError, match="Unknown column"):
        await call("auto", handler, "append_row", {"dataset": "people", "row": {"nope": 1}})
    assert handler.calls == []


# --------------------------------------------------------------------------- probe


@pytest.mark.parametrize(
    ("mode", "handler", "path"),
    [
        ("legacy", ScriptedHandler(), "push"),
        ("auto", ScriptedHandler(), "guard"),
        ("auto", None, "none"),
        ("legacy", None, "none"),
    ],
)
async def test_probe_reports_the_path(mode, handler, path):
    out = await call(mode, handler, "hil_probe", {})
    assert out["path"].startswith(path)
    assert out["protocol_version"] == ("2026-07-28" if mode == "auto" else "2025-11-25")
    assert (out["elicitation"] is None) == (handler is None)


# --------------------------------------------------------------------------- exp 4: app providers


def nodes(node, predicate) -> list[dict]:
    """Every dict in a Prefab payload tree for which predicate(node) holds."""
    found = []
    if isinstance(node, dict):
        if predicate(node):
            found.append(node)
        for value in node.values():
            found.extend(nodes(value, predicate))
    elif isinstance(node, list):
        for item in node:
            found.extend(nodes(item, predicate))
    return found


def of_type(type_: str):
    return lambda node: node.get("type") == type_


async def app_call(tool, args):
    async with Client(hil_apps.mcp) as client:
        return await client.call_tool(tool, args)


async def test_app_ui_tools_are_listed_by_the_dev_picker():
    async with Client(hil_apps.mcp) as client:
        tools = {t.name: t for t in await client.list_tools()}
    ui = {"request_approval", "choose", "collect_newperson", "review_delete"}
    for name in ui:
        wire = tools[name].model_dump(by_alias=True)
        assert _has_ui_resource(wire), name
        assert wire["_meta"]["ui"]["visibility"] == ["model"]
        _model_from_schema(name, tools[name].input_schema)
    for backend in ("add_person", "confirm_delete", "cancel_delete"):
        assert tools[backend].meta["ui"]["visibility"] == ["app"], backend


async def test_approval_card_only_posts_a_chat_message():
    result = await app_call("request_approval", {"summary": "Delete 28 Finance rows"})
    buttons = nodes(result.structured_content["view"], of_type("Button"))
    assert [b["label"] for b in buttons] == ["Reject", "Delete"]
    for button in buttons:
        actions = button["onClick"]
        sent = [a for a in actions if a["action"] == "sendMessage"]
        assert len(sent) == 1 and '"Delete 28 Finance rows" — I selected:' in sent[0]["content"]
        assert not [a for a in actions if a["action"] == "toolCall"]  # the server never hears back


async def test_choice_card_has_one_button_per_option():
    result = await app_call("choose", {"prompt": "Which dataset?", "options": ["people", "sales"]})
    buttons = nodes(result.structured_content["view"], of_type("Button"))
    assert [b["label"] for b in buttons] == ["people", "sales"]


async def test_new_person_form_submits_every_field(hil_data):
    result = await app_call("collect_newperson", {"prompt": "Add someone"})
    (form,) = nodes(result.structured_content["view"], of_type("Form"))
    names = [n["name"] for n in nodes(form, lambda n: "name" in n and "type" in n)]
    assert names == list(hil_apps.NewPerson.model_fields)
    assert list(hil_apps.NewPerson.model_fields) == list(hil_write.row_model("people").model_fields)
    (submit,) = form["onSubmit"] if isinstance(form["onSubmit"], list) else [form["onSubmit"]]
    assert submit["tool"].endswith("add_person")
    assert submit["arguments"] == {"data": {n: "{{ " + n + " }}" for n in names}}


async def test_stock_form_input_submits_no_values():
    """Gotcha D, pinned: FormInput passes on_submit as a list, so prefab-ui doesn't fill in the
    form's values and submit_form gets {}. When this fails, upstream fixed it: try FormInput."""
    from fastmcp import FastMCP
    from fastmcp.apps.form import FormInput

    stock = FastMCP("stock", providers=[FormInput(hil_apps.NewPerson)])
    async with Client(stock) as client:
        result = await client.call_tool("collect_newperson", {"prompt": "x"})
    (form,) = nodes(result.structured_content["view"], of_type("Form"))
    (submit,) = form["onSubmit"]
    assert submit["tool"].endswith("submit_form") and submit["arguments"] == {}


async def test_form_backend_appends_and_rejects_bad_data(hil_data):
    before = csvtools.count("people")
    submitted = {**NEW_PERSON, "city": "", "salary": "50000"}  # as a browser form sends them
    del submitted["active"]  # an unchecked checkbox is left out
    result = await app_call("add_person", {"data": submitted})
    assert result.data == "Appended Zed Test to people as id=201."
    assert csvtools.count("people") == before + 1
    assert (
        (hil_data / "people.csv")
        .read_text()
        .endswith("201,Zed Test,Finance,,50000,2024-02-03,false\n")
    )
    snapshot = sha(hil_data / "people.csv")
    with pytest.raises(ToolError):
        await app_call("add_person", {"data": {**NEW_PERSON, "salary": "lots"}})
    assert sha(hil_data / "people.csv") == snapshot


def review_token(result) -> str:
    (call,) = nodes(
        result.structured_content["view"],
        lambda n: n.get("action") == "toolCall" and n.get("tool", "").endswith("confirm_delete"),
    )
    return call["arguments"]["token"]


async def test_review_card_deletes_only_through_its_token(hil_data):
    async with Client(hil_apps.mcp) as client:
        result = await client.call_tool("review_delete", {"dataset": "people", "where": FINANCE})
        finance = csvtools.count("people", FINANCE)
        assert f"Delete {finance} of 200 rows" in result.content[0].text
        assert csvtools.count("people", FINANCE) == finance  # showing the card deletes nothing
        token = review_token(result)
        with pytest.raises(ToolError, match="Unknown or already used"):
            await client.call_tool("confirm_delete", {"token": "forged"})
        out = await client.call_tool("confirm_delete", {"token": token})
        assert out.structured_content["deleted"] == finance
        assert csvtools.count("people", FINANCE) == 0
        with pytest.raises(ToolError, match="Unknown or already used"):
            await client.call_tool("confirm_delete", {"token": token})


async def test_review_card_refuses_after_the_data_changed(hil_data):
    async with Client(hil_apps.mcp) as client:
        token = review_token(
            await client.call_tool("review_delete", {"dataset": "people", "where": FINANCE})
        )
        hil_write.append_row("people", NEW_PERSON)
        snapshot = sha(hil_data / "people.csv")
        with pytest.raises(ToolError, match="data changed since the review"):
            await client.call_tool("confirm_delete", {"token": token})
    assert sha(hil_data / "people.csv") == snapshot


async def test_review_card_cancel_burns_the_token(hil_data):
    async with Client(hil_apps.mcp) as client:
        token = review_token(
            await client.call_tool("review_delete", {"dataset": "people", "where": FINANCE})
        )
        await client.call_tool("cancel_delete", {"token": token})
        with pytest.raises(ToolError, match="Unknown or already used"):
            await client.call_tool("confirm_delete", {"token": token})


# --------------------------------------------------------------------------- exp 7: confirm gate


def counting_server():
    """A gated server whose write tool counts its runs, plus a read-only and a self-guarded tool."""
    from fastmcp import FastMCP

    server = FastMCP("counting")
    runs = []

    @server.tool
    def bump(by: int = 1) -> int:
        runs.append(by)
        return len(runs)

    @server.tool(annotations={"readOnlyHint": True})
    def peek() -> int:
        return len(runs)

    server.mount(hil_server.mcp, namespace="hil")
    server.add_middleware(hil_gate.ConfirmGate())
    return server, runs


async def gated_call(mode, handler, tool, args):
    server, runs = counting_server()
    async with Client(server, mode=mode, elicitation_handler=handler) as client:
        return (await client.call_tool(tool, args)).data, runs


@pytest.mark.parametrize("mode", MODES)
async def test_gate_asks_and_runs_on_accept(mode):
    handler = ScriptedHandler(True)
    data, runs = await gated_call(mode, handler, "bump", {"by": 2})
    assert data == 1 and runs == [2]
    assert handler.calls[0].message == "Allow bump(by=2)?"
    assert handler.calls[0].schema["properties"]["value"]["title"] == "Allow this tool call?"


@pytest.mark.parametrize("mode", MODES)
@pytest.mark.parametrize(
    ("answer", "reason"),
    [(DECLINE, "declined"), (CANCEL, "cancelled"), (False, "answered no"), (None, "can't show")],
)
async def test_gate_refusal_never_runs_the_tool(mode, answer, reason):
    handler = None if answer is None else ScriptedHandler(answer)
    server, runs = counting_server()
    async with Client(server, mode=mode, elicitation_handler=handler) as client:
        with pytest.raises(ToolError, match=f"Call to bump not allowed: .*{reason}"):
            await client.call_tool("bump", {})
    assert runs == []


@pytest.mark.parametrize("mode", MODES)
async def test_gate_passes_read_only_tools_without_asking(mode):
    handler = ScriptedHandler()
    data, _ = await gated_call(mode, handler, "peek", {})
    assert data == 0 and handler.calls == []


@pytest.mark.parametrize("mode", MODES)
async def test_self_guarded_tools_are_asked_once(hil_data, mode):
    handler = ScriptedHandler(True)
    server, _ = counting_server()
    async with Client(server, mode=mode, elicitation_handler=handler) as client:
        out = await client.call_tool("hil_delete_rows", {"dataset": "people", "where": FINANCE})
    assert out.structured_content["outcome"] == "done"
    assert [c.message[:6] for c in handler.calls] == ["Delete"]


async def test_gate_lookup_follows_mounts():
    handler = ScriptedHandler()
    async with Client(hil_gate.mcp, elicitation_handler=handler) as client:
        assert (await client.call_tool("csv_count", {"dataset": "people"})).data == 200
        with pytest.raises(ToolError, match="hello_add not allowed: the user declined"):
            handler.answers.append(DECLINE)
            await client.call_tool("hello_add", {"a": 2, "b": 3})
    assert [c.message for c in handler.calls] == ["Allow hello_add(a=2, b=3)?"]


async def test_custom_decide_hook_is_the_stage_11_seam():
    """A non-human decision (here: a static policy) plugs into the same middleware."""
    from fastmcp import FastMCP

    async def policy(ctx, name, arguments, tool):
        return hil_gate.Verdict(arguments.get("by", 1) <= 5, "policy: by must be <= 5")

    server = FastMCP("policy")

    @server.tool
    def bump(by: int = 1) -> int:
        return by

    server.add_middleware(hil_gate.ConfirmGate(decide=policy))
    async with Client(server) as client:
        assert (await client.call_tool("bump", {"by": 3})).data == 3
        with pytest.raises(ToolError, match="policy: by must be <= 5"):
            await client.call_tool("bump", {"by": 9})


# --------------------------------------------------------------------------- exp 6: proxies


def stdio_hil_server():
    import os
    import sys

    from fastmcp.client.transports import StdioTransport

    return StdioTransport(
        command=sys.executable,
        args=[str(find_repo_root() / "experiments" / "08_hil" / "hil_server.py")],
        env=dict(os.environ),  # carries OC_FASTMCP_DATA_DIR to the child
        cwd=str(find_repo_root()),
    )


@pytest.mark.parametrize(
    ("label", "mode", "outcome"),
    [
        # Pinned (probe P6): the guard pattern crosses every layer; push elicitation crosses
        # mounts and in-process proxies but not a proxy to a stdio upstream, where the tool's
        # ctx.elicit fails and it falls back to a dry run (fail closed).
        ("mount", "auto", "done"),
        ("mount", "legacy", "done"),
        ("in-process proxy", "auto", "done"),
        ("in-process proxy", "legacy", "done"),
        ("stdio upstream", "auto", "done"),
        ("stdio upstream", "legacy", "done"),
        ("stdio-backed proxy", "auto", "done"),
        ("stdio-backed proxy", "legacy", "dry_run"),
    ],
)
async def test_elicitation_through_composition(hil_data, label, mode, outcome):
    from fastmcp import FastMCP
    from fastmcp.server import create_proxy

    tool = "delete_rows"
    if label == "mount":
        target = FastMCP("outer")
        target.mount(hil_server.mcp, namespace="hil")
        tool = "hil_delete_rows"
    elif label == "in-process proxy":
        target = create_proxy(hil_server.mcp)
    elif label == "stdio upstream":
        target = stdio_hil_server()
    else:
        target = create_proxy(stdio_hil_server())
    async with Client(target, mode=mode, elicitation_handler=ScriptedHandler(True)) as client:
        out = (
            await client.call_tool(tool, {"dataset": "people", "where": FINANCE})
        ).structured_content
    assert out["outcome"] == outcome
    assert (csvtools.count("people", FINANCE) == 0) == (outcome == "done")
