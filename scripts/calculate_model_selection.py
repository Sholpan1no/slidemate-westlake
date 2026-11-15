#!/usr/bin/env python3
"""Offline decision-scenario arithmetic; never imports providers or reads credentials."""
from __future__ import annotations

import argparse
from decimal import Decimal, InvalidOperation
import hashlib
import json
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
DEFAULT_INPUT = ROOT / "docs/research/model-selection-cost-inputs.json"
LABELS = {"sourced", "calculated", "assumption", "unknown"}


def value(cell):
    if not isinstance(cell, dict) or cell.get("classification") not in LABELS:
        raise ValueError("every quantitative input needs a classification")
    raw = cell.get("value")
    if raw == "unknown":
        if cell["classification"] != "unknown":
            raise ValueError("unknown values need classification unknown")
        return None
    if cell["classification"] == "unknown" or isinstance(raw, bool):
        raise ValueError("invalid quantitative input")
    try:
        number = Decimal(str(raw))
    except InvalidOperation as exc:
        raise ValueError("expected a number or unknown") from exc
    if not number.is_finite() or number < 0:
        raise ValueError("quantities must be finite and nonnegative")
    return number


def result(number, formula, *, reason=None):
    if number is None:
        return {"value": "unknown", "classification": "unknown", "formula": formula,
                "reason": reason or "at least one required input is unknown"}
    return {"value": format(number, "f"), "classification": "calculated", "formula": formula}


def multiply(*numbers):
    if any(n is None for n in numbers):
        return None
    total = Decimal(1)
    for number in numbers:
        total *= number
    return total


def add(*numbers):
    return None if any(n is None for n in numbers) else sum(numbers, Decimal(0))


def token_cost(calls, token_budget, rate):
    inp, out = value(token_budget["input"]), value(token_budget["output"])
    pi, po = value(rate["input"]), value(rate["output"])
    # An explicitly disabled component costs zero; an unknown price never becomes zero.
    if calls == 0:
        return Decimal(0)
    total = add(multiply(calls, inp, pi), multiply(calls, out, po))
    return None if total is None else total / Decimal(1000000)


def family_check(configuration, models):
    g = models[configuration["generator"]]["family_group"]
    j = models[configuration["primary_judge"]]["family_group"]
    k = models[configuration["second_judge"]]["family_group"]
    student = models[configuration["simulated_student"]]["family_group"]
    systems = {"SlideMate": g, "Plain LLM": g, "Bloom-CoT": g,
               "Auto-Slides question stage": g, "Auto-Slides upstream stage": "unknown",
               "NotebookLM": "unknown"}
    known = [x for x in systems.values() if x != "unknown"]
    primary = "no" if j in known else "unknown"
    third = "yes" if len({g, j, k}) == 3 else "no"
    return {"evaluated_system_families": systems, "simulated_student_family": student,
            "primary_different_from_all_evaluated_systems": primary,
            "third_family_among_generator_and_judges": third,
            "overall": "no" if primary == "no" or third == "no" else "unknown",
            "reason": "NotebookLM and upstream Auto-Slides families are unresolved; family groups are conservative planning groups, not deployment identities."}


def calculate(data):
    workload = data["workload"]
    r = value(workload["repeats"])
    v = value(workload["language_variants_per_lecture"])
    q = value(workload["retained_questions_per_system"])
    c = value(workload["curator_units"])
    opponents = value(workload["opponents"])
    judges = value(workload["judges"])
    orders = value(workload["orders"])
    if judges != 2 or orders != 2 or opponents != 4:
        raise ValueError("this scenario requires four opponents, two judges and two orders")
    rows = []
    for config_name, config in data["configurations"].items():
        for lectures_cell in data["lecture_scenarios"]:
            lectures = value(lectures_cell)
            for scenario_name, scenario in data["scenarios"].items():
                repair = value(scenario["revision_rounds_per_question"])
                units = multiply(lectures, r, v)
                pairs = multiply(units, opponents, q)
                per_judge = multiply(pairs, orders)
                calls = {
                    "curator": units,
                    "initial_draft": multiply(units, c),
                    "critic": multiply(units, q, None if repair is None else 1 + repair),
                    "revision": multiply(units, q, repair),
                    "plain_llm": units,
                    "bloom_cot": units,
                    "autoslides_question_stage": units,
                    "primary_pairwise": per_judge,
                    "second_pairwise": per_judge,
                }
                role_for = {name: "generator" for name in calls}
                role_for.update(primary_pairwise="primary_judge", second_pairwise="second_judge")
                # Supplemental counts refer to all repeats/languages of one lecture.
                # Held-out counts refer to one applicable lecture, not automatically all five.
                applicable = value(workload["held_out_lecture_count"][str(int(lectures))])
                if applicable is not None and applicable > lectures:
                    raise ValueError("held-out lecture count exceeds total lectures")
                for name, component in data["supplemental_components"].items():
                    count = value(component["calls_per_applicable_lecture"])
                    calls[name] = multiply(applicable if component.get("held_out") else lectures, count)
                    role_for[name] = component["role"]
                stages = {}
                for name, count in calls.items():
                    role = role_for[name]
                    budget_name = name if name in data["token_budgets"] else data["supplemental_components"][name]["token_budget"]
                    model = data["models"][config[role]]
                    cost = token_cost(count, data["token_budgets"][budget_name], model["price_per_million_usd"])
                    stages[name] = {"model": config[role], "role": role,
                                   "calls": result(count, "see scenario formulas and labeled inputs"),
                                   "cost_usd": result(cost, "calls*(input_tokens*input_rate+billable_output_tokens*output_rate)/1000000")}
                core = [n for n in calls if n not in data["supplemental_components"]]
                core_calls = add(*(calls[n] for n in core))
                core_cost = add(*(None if stages[n]["cost_usd"]["value"] == "unknown" else Decimal(stages[n]["cost_usd"]["value"]) for n in core))
                all_calls = add(*calls.values())
                stage_total = add(*(None if s["cost_usd"]["value"] == "unknown" else Decimal(s["cost_usd"]["value"]) for s in stages.values()))
                external = multiply(lectures, value(workload["external_acquisition_usd_per_lecture"]))
                retry_extra = value(workload["retry_allowance_fraction"])
                total = add(stage_total, external)
                total = multiply(total, None if retry_extra is None else 1 + retry_extra)
                rows.append({"configuration": config_name, "lectures": lectures_cell,
                             "scenario": scenario_name, "stages": stages,
                             "scenario_pairs": result(pairs, "L*R*language_variants*opponents*retained_questions; assumes complete matching"),
                             "pairwise_calls": result(multiply(pairs, judges, orders), "2*J*P=4P"),
                             "priced_core_calls": result(core_calls, "sum(core stage calls), excluding unresolved components"),
                             "priced_core_subtotal_usd": result(core_cost, "sum(authoring and pairwise token costs); excludes unresolved stages"),
                             "complete_calls_before_retries": result(all_calls, "sum(all modeled stage calls)"),
                             "complete_cost_usd": result(total, "(all modeled token costs+external acquisition costs)*(1+retry allowance)"),
                             "runtime_seconds": result(None, "requires effective quota, concurrency and measured/task-relevant latency", reason="account limits and execution latency are unknown"),
                             "caps": data["requested_caps"]})
    return {"scope": data["scope"], "classification_legend": sorted(LABELS),
            "family_checks": {name: family_check(config, data["models"]) for name, config in data["configurations"].items()},
            "results": rows,
            "limits": ["Decision scenarios, not approved experiment configs or measured costs.",
                       "Core subtotals are not full-pipeline estimates or recommended spending caps.",
                       "One language version per lecture is an explicit assumption; bilingual coverage does not automatically double every lecture.",
                       "Output-token budgets include assumed billable reasoning tokens; actual parameter compatibility is unknown.",
                       "Unknown supplemental calls, external fees or retry allowance keep the complete total unknown.",
                       "Scenario pair counts assume complete matching; actual P remains unknown until matching is frozen."]}


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--input", type=Path, default=DEFAULT_INPUT)
    parser.add_argument("--output", type=Path)
    parser.add_argument("--details", action="store_true", help="include every component's calls and cost")
    parser.add_argument("--repeats", type=int, help="sensitivity only; does not change the experiment protocol")
    parser.add_argument("--judge-output-tokens", type=int, help="billable output per judge call, including reasoning")
    args = parser.parse_args(argv)
    if args.repeats is not None and args.repeats < 1:
        parser.error("--repeats must be positive")
    if args.judge_output_tokens is not None and args.judge_output_tokens < 1:
        parser.error("--judge-output-tokens must be positive")
    data = json.loads(args.input.read_text())
    overrides = {}
    if args.repeats is not None:
        cell = {"value": args.repeats, "classification": "assumption",
                "evidence_ref": "CLI sensitivity override; not a protocol decision"}
        data["workload"]["repeats"] = cell
        overrides["repeats"] = cell
    if args.judge_output_tokens is not None:
        cell = {"value": args.judge_output_tokens, "classification": "assumption",
                "evidence_ref": "CLI output-budget sensitivity; includes all billable reasoning"}
        for name in ("primary_pairwise", "second_pairwise"):
            data["token_budgets"][name]["output"] = cell
        overrides["judge_output_tokens"] = cell
    output = calculate(data)
    output["scenario_overrides"] = overrides
    output["requested_caps"] = data["requested_caps"]
    if not args.details:
        output["results"] = [{key: val for key, val in row.items() if key not in {"stages", "caps"}}
                             for row in output["results"]]
    output["input_sha256"] = hashlib.sha256(args.input.read_bytes()).hexdigest()
    output["calculator_sha256"] = hashlib.sha256(Path(__file__).read_bytes()).hexdigest()
    encoded = json.dumps(output, indent=2, sort_keys=True) + "\n"
    if args.output:
        args.output.write_text(encoded)
    else:
        print(encoded, end="")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
