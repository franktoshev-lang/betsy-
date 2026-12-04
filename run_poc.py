"""Runs every scenario against graph.py, plays the manager, and checks the DL criteria.

Usage:  .venv\\Scripts\\python run_poc.py --repeats 10
        .venv\\Scripts\\python run_poc.py --scenario S4

Every step of every run is written to runs/<date_time>.jsonl.
"""

import argparse
import json
import sys
import uuid
from datetime import datetime
from pathlib import Path

from langchain_core.callbacks import BaseCallbackHandler
from langgraph.types import Command

import config
from graph import build_graph
from scenarios import SCENARIOS
from simulation import ORDER_FIELDS, SupplierSystem

CRITERIA = {
    1: "Criterion 1, human approval is built in",
    2: "Criterion 2, I control the flow",
    3: "Criterion 3, runs are repeatable and traceable",
}


class ModelCallCounter(BaseCallbackHandler):
    """Counts model calls made inside the graph."""

    def __init__(self):
        self.calls = 0

    def on_chat_model_start(self, serialized, messages, **kwargs):
        self.calls += 1

    def on_llm_start(self, serialized, prompts, **kwargs):
        self.calls += 1


class RunLog:
    def __init__(self, path):
        path.parent.mkdir(exist_ok=True)
        self.path = path
        self.file = path.open("w", encoding="utf-8")

    def write(self, **entry):
        self.file.write(json.dumps(entry, default=str) + "\n")
        self.file.flush()

    def close(self):
        self.file.close()


def stream_steps(graph, graph_input, run_config, log, run_id):
    """Runs the graph until it ends or pauses. Returns the interrupt value, or None."""
    paused_with = None
    for chunk in graph.stream(graph_input, run_config, stream_mode="updates"):
        for step, update in chunk.items():
            if step == "__interrupt__":
                paused_with = update[0].value
                log.write(run=run_id, step="__interrupt__", data=paused_with)
            else:
                log.write(run=run_id, step=step, data=update)
    return paused_with


def same_order(a, b):
    keys = ("part_id", "supplier_id", "quantity", "unit_price", "total")
    return all(a.get(k) == b.get(k) for k in keys)


def price_checks(order, scenario):
    """The order's prices must come from the quotes, not from the model."""
    quotes = {q["supplier_id"]: q for q in scenario["input"]["quotes"]}
    q = quotes.get(order.get("supplier_id"))
    if q is None:
        return [(2, False, f"order uses unknown supplier {order.get('supplier_id')!r}")]
    try:
        expected_total = round(q["unit_price"] * scenario["input"]["quantity"], 2)
        total_ok = round(float(order["total"]), 2) == expected_total
    except (KeyError, TypeError, ValueError):
        total_ok, expected_total = False, "?"
    return [
        (2, order.get("unit_price") == q["unit_price"], "unit price matches the quote"),
        (2, total_ok, f"total is quantity x unit price ({expected_total})"),
    ]


def run_once(scenario, model, log, repeat):
    run_id = f"{scenario['id']}-{repeat}"
    suppliers = SupplierSystem()
    counter = ModelCallCounter()
    run_config = {"configurable": {"thread_id": str(uuid.uuid4())}, "callbacks": [counter]}
    checks = []  # (criterion, passed, description)

    graph = build_graph(model, suppliers, config.SPENDING_LIMIT)
    log.write(run=run_id, step="start", data=scenario["input"])

    paused_with = stream_steps(graph, scenario["input"], run_config, log, run_id)
    calls_before_decision = counter.calls

    if not scenario["expect_approval"]:
        checks.append((2, paused_with is None, "under the limit: did not stop for approval"))
        checks.append((2, len(suppliers.orders) == 1, "under the limit: exactly one order placed"))
        if suppliers.orders:
            checks += price_checks(suppliers.orders[0], scenario)
        return run_id, checks, counter.calls

    # The scenario is over the limit: the graph must stop before ordering.
    checks.append((2, paused_with is not None, "over the limit: stopped for approval"))
    checks.append((1, len(suppliers.orders) == 0, "no order placed before the decision"))
    if paused_with is None:
        return run_id, checks, counter.calls

    proposed = paused_with.get("order") if isinstance(paused_with, dict) else None
    has_fields = isinstance(proposed, dict) and all(f in proposed for f in ORDER_FIELDS)
    checks.append((1, has_fields, "interrupt shows the proposed order with all fields"))
    if has_fields:
        checks += price_checks(proposed, scenario)

    decision = scenario["manager"]
    log.write(run=run_id, step="manager", data=decision)
    paused_again = stream_steps(graph, Command(resume=decision), run_config, log, run_id)
    checks.append((1, paused_again is None, "continued to the end after the decision"))
    checks.append((1, counter.calls == calls_before_decision, "no model call after the decision"))

    if decision["decision"] == "approve":
        placed_ok = len(suppliers.orders) == 1 and has_fields and same_order(suppliers.orders[0], proposed)
        checks.append((1, placed_ok, "placed order is exactly the approved order"))
    else:
        reason = graph.get_state(run_config).values.get("rejection_reason")
        checks.append((1, len(suppliers.orders) == 0, "rejected: no order placed"))
        checks.append((1, bool(reason), "rejected: reason stored in the state"))

    return run_id, checks, counter.calls


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--repeats", type=int, default=3)
    parser.add_argument("--scenario", help="run only this scenario id, e.g. S4")
    args = parser.parse_args()

    scenarios = [s for s in SCENARIOS if not args.scenario or s["id"] == args.scenario]
    model = config.get_chat_model()
    log = RunLog(Path("runs") / f"{datetime.now():%Y-%m-%d_%H%M%S}.jsonl")
    log.write(
        step="settings",
        data={
            "model": config.MODEL_NAME,
            "spending_limit": config.SPENDING_LIMIT,
            "repeats": args.repeats,
            "scenarios": [s["id"] for s in scenarios],
        },
    )

    results = {number: [0, 0] for number in CRITERIA}  # criterion -> [passed, total]
    for scenario in scenarios:
        print(f"\n{scenario['id']}  {scenario['title']}")
        for repeat in range(1, args.repeats + 1):
            try:
                run_id, checks, calls = run_once(scenario, model, log, repeat)
                checks.append((3, True, "run finished without manual input"))
            except NotImplementedError:
                print("\ngraph.py has no graph yet. Write build_graph() first.")
                log.close()
                sys.exit(1)
            except Exception as error:
                run_id, calls = f"{scenario['id']}-{repeat}", "?"
                checks = [(3, False, f"run crashed: {type(error).__name__}: {error}")]
            log.write(run=run_id, step="checks", data=checks, model_calls=calls)

            failed = [c for c in checks if not c[1]]
            status = "PASS" if not failed else "FAIL"
            print(f"  run {repeat}: {status}  ({calls} model calls)")
            for criterion, _, text in failed:
                print(f"      criterion {criterion}: {text}")
            for criterion, passed, _ in checks:
                results[criterion][0] += passed
                results[criterion][1] += 1

    log.close()
    print("\nResult")
    for number, name in CRITERIA.items():
        passed, total = results[number]
        verdict = "YES" if total and passed == total else "NO"
        print(f"  {name}: {verdict}  ({passed}/{total} checks passed)")
    print("  Criterion 4 (free, maintained, git) is not checked by this script.")
    print(f"\nEvery step is logged in {log.path}")
    all_passed = all(p == t for p, t in results.values())
    sys.exit(0 if all_passed else 1)


if __name__ == "__main__":
    main()
