import pytest

from app.domain.conditions import evaluate_clause
from app.domain.templating import render
from app.errors import Conflict, NodeError
from tests.conftest import FlakyProvider, edge, make_app, node, note, run, statuses

BRANCHING = {
    "nodes": [
        node("c", "condition", {"all": [{"left": "{{trigger.amount}}", "op": "gt", "right": 100}]}),
        note("big"),
        note("small"),
        note("after_small"),
        note("join"),
    ],
    "edges": [
        edge("c", "big", "true"),
        edge("c", "small", "false"),
        edge("small", "after_small"),
        edge("big", "join"),
        edge("after_small", "join"),
    ],
}
CLASSIFY = {"text": "{{trigger.text}}", "labels": ["sales", "other"], "hints": {"sales": ["price"]}}


@pytest.mark.parametrize(
    "amount, ran, skipped",
    [
        (500, {"c", "big", "join"}, {"small", "after_small"}),
        (5, {"c", "small", "after_small", "join"}, {"big"}),
    ],
)
def test_conditional_branching_skips_inactive_paths(env, amount, ran, skipped):
    app, users, _ = env
    result = run(app, users["editor"], BRANCHING, {"amount": amount})
    assert result["status"] == "succeeded"
    assert {k for k, v in statuses(result).items() if v == "succeeded"} == ran
    assert {k for k, v in statuses(result).items() if v == "skipped"} == skipped


def test_templates_keep_types_and_never_rescan_values():
    context = {"trigger": {"n": 3, "evil": "{{secrets.KEY}}"}}
    assert render("{{trigger.n}}", context) == 3
    assert render("v={{trigger.evil}}", context) == "v={{secrets.KEY}}"
    assert render("{{trigger.missing?}}", context) is None
    with pytest.raises(NodeError):
        render("{{trigger.missing}}", context)


@pytest.mark.parametrize(
    "left, op, right, expected",
    [
        ("1,200", "gt", 1000, True),
        (None, "gt", 0, False),
        ("Yes", "eq", "yes", True),
        ("hello world", "contains", "World", True),
        ("", "empty", None, True),
        ("a", "in", ["a", "b"], True),
    ],
)
def test_condition_operators(left, op, right, expected):
    assert evaluate_clause(left, op, right) is expected


def test_transform_and_validate_nodes(env):
    app, users, _ = env
    result = run(
        app,
        users["editor"],
        {
            "nodes": [
                node(
                    "t",
                    "transform",
                    {
                        "fields": {
                            "tier": {
                                "value": "{{trigger.plan}}",
                                "op": "lower",
                                "map": {"pro": "gold"},
                                "default": "basic",
                            },
                            "total": {"value": "{{trigger.total}}", "op": "number"},
                        }
                    },
                ),
                node(
                    "v",
                    "validate",
                    {
                        "record": "{{nodes.t.output}}",
                        "required": ["tier", "owner"],
                        "flags": [{"left": "{{nodes.t.output.total}}", "op": "gt", "right": 10, "message": "large"}],
                    },
                ),
            ],
            "edges": [edge("t", "v")],
        },
        {"plan": "PRO", "total": "1,500"},
    )
    outputs = {s["node_id"]: s["output"] for s in result["steps"]}
    assert outputs["t"] == {"tier": "gold", "total": 1500.0}
    assert outputs["v"]["missing"] == ["owner"] and outputs["v"]["flags"] == ["large"]


def test_missing_template_value_fails_execution_and_stops(env):
    app, users, _ = env
    result = run(app, users["editor"], {"nodes": [note("a", "{{trigger.nope}}"), note("b")], "edges": [edge("a", "b")]})
    assert result["status"] == "failed" and statuses(result) == {"a": "failed"}
    assert "trigger.nope" in result["error"]


def test_retry_succeeds_after_transient_failures():
    llm = FlakyProvider(failures=2)
    app, users, _ = make_app(llm=llm)
    result = run(
        app,
        users["editor"],
        {"nodes": [node("c", "ai_classify", CLASSIFY, retry={"max_attempts": 3})]},
        {"text": "price?"},
    )
    assert result["status"] == "succeeded" and result["steps"][0]["attempts"] == 3 and llm.calls == 3


@pytest.mark.parametrize("retryable, attempts", [(True, 2), (False, 1)])
def test_retries_are_bounded_and_permanent_errors_are_not_retried(retryable, attempts):
    llm = FlakyProvider(failures=99, retryable=retryable)
    app, users, _ = make_app(llm=llm)
    result = run(
        app, users["editor"], {"nodes": [node("c", "ai_classify", CLASSIFY, retry={"max_attempts": 2})]}, {"text": "x"}
    )
    assert result["status"] == "failed" and llm.calls == attempts


def test_backoff_waits_for_the_scheduler():
    app, users, clock = make_app(llm=FlakyProvider(failures=1))
    result = run(
        app,
        users["editor"],
        {"nodes": [node("c", "ai_classify", CLASSIFY, retry={"max_attempts": 2, "backoff_seconds": 30})]},
        {"text": "x"},
    )
    assert result["status"] == "waiting"
    assert app.scheduler.tick()["resumed"] == 0
    clock.advance(seconds=31)
    app.scheduler.tick()
    assert app.executions.get(users["editor"], result["id"])["status"] == "succeeded"


def test_invalid_model_label_is_rejected():
    app, users, _ = make_app(llm=FlakyProvider(text='{"label": "hacked"}'))
    result = run(app, users["editor"], {"nodes": [node("c", "ai_classify", CLASSIFY)]}, {"text": "x"})
    assert result["status"] == "failed" and "allowed set" in result["error"]


def test_delay_pauses_and_resumes(env):
    app, users, clock = env
    result = run(
        app, users["editor"], {"nodes": [node("d", "delay", {"seconds": 600}), note("n")], "edges": [edge("d", "n")]}
    )
    assert result["status"] == "waiting"
    assert not app.orchestrator.run(result["id"])  # not due yet
    clock.advance(seconds=601)
    app.scheduler.tick()
    assert app.executions.get(users["editor"], result["id"])["status"] == "succeeded"


def test_cancel_paused_execution(env):
    app, users, clock = env
    result = run(
        app, users["editor"], {"nodes": [node("d", "delay", {"seconds": 600}), note("n")], "edges": [edge("d", "n")]}
    )
    assert app.executions.cancel(users["editor"], result["id"])["status"] == "cancelled"
    clock.advance(seconds=601)
    app.scheduler.tick()
    assert app.store.find("notifications") == []
    with pytest.raises(Conflict):
        app.executions.cancel(users["editor"], result["id"])


def test_cancel_while_running_stops_before_next_step(env):
    app, users, _ = env
    app.dispatcher.auto_run = False
    workflow, _ = app.workflows.create(
        users["editor"], "w", {"nodes": [note("a"), note("b")], "edges": [edge("a", "b")]}
    )
    execution, _ = app.executions.run_manual(users["editor"], workflow["id"], {})
    session = app.runner.claim(execution["id"], "w1", "local")
    assert app.runner.claim(execution["id"], "w2", "local") is None  # duplicate delivery
    assert app.runner.execute(session, app.runner.plan(session))
    app.executions.cancel(users["editor"], execution["id"])
    assert app.runner.plan(session) is None
    assert app.executions.get(users["editor"], execution["id"])["status"] == "cancelled"


@pytest.mark.parametrize(
    "definition, expected",
    [
        ({"nodes": [node("a", "transform", {"fields": {"x": {"value": 1}}})]}, "succeeded"),
        ({"nodes": [note("a")]}, "failed"),  # side effects are never silently repeated
    ],
)
def test_recovery_after_worker_crash(env, definition, expected):
    app, users, clock = env
    app.dispatcher.auto_run = False
    workflow, _ = app.workflows.create(users["editor"], "w", definition)
    execution, _ = app.executions.run_manual(users["editor"], workflow["id"], {})
    app.runner.claim(execution["id"], "dead-worker", "local")
    app.store.insert(
        "step_executions",
        {
            "execution_id": execution["id"],
            "node_id": "a",
            "node_type": definition["nodes"][0]["type"],
            "status": "running",
            "attempts": 1,
            "created_at": clock.now(),
        },
    )
    clock.advance(seconds=700)
    app.dispatcher.queue.clear()
    app.scheduler.tick()
    app.dispatcher.drain()
    assert app.executions.get(users["editor"], execution["id"])["status"] == expected


def test_http_node_success_retry_and_secret_handling(server):
    app, users, _ = make_app(http=server.client)
    app.secrets.create(users["admin"], "API_KEY", "super-secret-value", ["127.0.0.1"])
    server.responses = [(503, {}, {}), (200, {"echo": "super-secret-value"}, {})]
    result = run(
        app,
        users["editor"],
        {
            "nodes": [
                node(
                    "h",
                    "http_request",
                    {
                        "method": "POST",
                        "url": server.url + "/crm",
                        "headers": {"X-Key": "{{secrets.API_KEY}}"},
                        "body": {"id": "{{trigger.id}}"},
                    },
                    retry={"max_attempts": 2},
                )
            ]
        },
        {"id": 7},
    )
    assert result["status"] == "succeeded"
    assert server.requests[-1]["headers"]["X-Key"] == "super-secret-value"
    everything = str([result, app.store.find("execution_logs"), app.store.find("step_executions")])
    assert "super-secret-value" not in everything


def test_secret_is_not_sent_to_other_hosts(server):
    app, users, _ = make_app(http=server.client)
    app.secrets.create(users["admin"], "API_KEY", "super-secret-value", ["api.example.com"])
    result = run(
        app,
        users["editor"],
        {"nodes": [node("h", "http_request", {"url": server.url, "headers": {"X-Key": "{{secrets.API_KEY}}"}})]},
    )
    assert result["status"] == "failed" and server.requests == []


def test_ssrf_blocked_in_workflow(env):
    app, users, _ = env
    result = run(
        app, users["editor"], {"nodes": [node("h", "http_request", {"url": "http://169.254.169.254/latest/meta-data"})]}
    )
    assert result["status"] == "failed" and "Blocked request" in result["error"]
