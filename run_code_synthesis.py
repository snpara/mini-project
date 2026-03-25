#!/usr/bin/env python3
"""
Directly invoke MOAR's SwapWithCodeDirective on a pipeline's reduce operation.

This does exactly what MOAR's optimizer does internally when it selects Code Synthesis,
but without the random UCB tree search. The LLM agent analyzes sample data and
generates Python code to replace the reduce operation.

Usage:
    python run_code_synthesis.py --all              # all scenarios, code + LLM
    python run_code_synthesis.py --all --no-llm     # all scenarios, code only
    python run_code_synthesis.py <scenario_dir>     # single scenario
"""

import json
import os
import subprocess
import sys
from copy import deepcopy
from datetime import datetime
from io import StringIO
from pathlib import Path

import yaml


class Logger:
    """Tee output to both console and log file."""

    def __init__(self, log_path: Path):
        self.log_path = log_path
        self.buffer = StringIO()

    def print(self, *args, **kwargs):
        msg = " ".join(str(a) for a in args)
        print(msg, **kwargs)
        self.buffer.write(msg + "\n")

    def save(self):
        with open(self.log_path, "w") as f:
            f.write(self.buffer.getvalue())


log = None  # global logger


def load_pipeline(scenario_dir: Path) -> dict:
    yaml_path = scenario_dir / "pipeline_llm.yaml"
    with open(yaml_path) as f:
        return yaml.safe_load(f)


def find_reduce_ops(pipeline: dict) -> list[str]:
    return [
        op["name"]
        for op in pipeline.get("operations", [])
        if op.get("type") == "reduce"
    ]


def run_code_synthesis(scenario_dir: Path, pipeline: dict, target_op: str) -> dict:
    """Call SwapWithCodeDirective to generate code_reduce. Returns modified pipeline."""
    from docetl.reasoning_optimizer.directives.swap_with_code import SwapWithCodeDirective

    directive = SwapWithCodeDirective()
    data_path = str((scenario_dir / "data.json").resolve())
    operators = pipeline["operations"]
    default_model = pipeline.get("default_model", "gpt-4o-mini")

    log.print(f"  Invoking SwapWithCodeDirective on '{target_op}'...")
    log.print(f"  Agent model: {default_model}")

    max_retries = 3
    for attempt in range(1, max_retries + 1):
        try:
            new_ops, _, cost = directive.instantiate(
                operators=deepcopy(operators),
                target_ops=[target_op],
                agent_llm=default_model,
                message_history=[],
                global_default_model=default_model,
                input_file_path=data_path,
                pipeline_code=pipeline,
            )
            break
        except Exception as e:
            if attempt < max_retries:
                log.print(f"  Attempt {attempt} failed, retrying...")
            else:
                raise

    log.print(f"  Synthesis cost: ${cost:.4f}")
    log.print(f"  Original ops: {[op['name'] for op in operators]}")
    log.print(f"  New ops:      {[op['name'] for op in new_ops]}")

    # Keep only the code_reduce; drop the map (its prompt often references
    # wrong fields, and the code_reduce already returns the correct schema).
    code_reduce_ops = [op for op in new_ops if op.get("type") == "code_reduce"]
    if not code_reduce_ops:
        raise RuntimeError("SwapWithCodeDirective did not produce a code_reduce op")
    code_op = code_reduce_ops[0]

    log.print(f"\n  Generated code_reduce '{code_op['name']}':")
    log.print("  " + "-" * 60)
    for line in code_op["code"].split("\n"):
        log.print(f"    {line}")
    log.print("  " + "-" * 60)

    new_pipeline = deepcopy(pipeline)
    new_pipeline["operations"] = [code_op]
    new_pipeline.pop("optimizer_config", None)

    for step in new_pipeline.get("pipeline", {}).get("steps", []):
        step["operations"] = [code_op["name"]]

    return new_pipeline


def save_pipeline(pipeline: dict, path: Path):
    with open(path, "w") as f:
        yaml.dump(pipeline, f, default_flow_style=False, sort_keys=False)


def run_pipeline(docetl_bin: str, yaml_path: Path) -> float:
    log.print(f"  Running: docetl run {yaml_path.name}")
    result = subprocess.run(
        [docetl_bin, "run", str(yaml_path)],
        capture_output=True, text=True, cwd=str(yaml_path.parent),
    )
    if result.returncode != 0:
        log.print(f"  ERROR: {result.stderr[-300:]}")
        return -1
    for line in result.stdout.split("\n") + result.stderr.split("\n"):
        if "Cost:" in line:
            try:
                return float(line.split("Cost:")[1].strip().split()[0].replace("$", ""))
            except (ValueError, IndexError):
                pass
    return 0.0


def evaluate_results(scenario_dir: Path, llm_path: Path, code_path: Path):
    eval_script = scenario_dir / "evaluate.py"
    if not eval_script.exists():
        log.print("  No evaluate.py found")
        return

    import importlib.util
    spec = importlib.util.spec_from_file_location("eval_module", eval_script)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)

    eval_func = None
    for _, obj in vars(module).items():
        if callable(obj) and hasattr(obj, "_docetl_eval"):
            eval_func = obj
            break
    if eval_func is None:
        return

    data_path = str((scenario_dir / "data.json").resolve())
    log.print("\n  === Evaluation Results ===")

    llm_metrics = None
    if llm_path.exists():
        llm_metrics = eval_func(data_path, str(llm_path))
        log.print(f"  LLM pipeline:  accuracy = {llm_metrics['accuracy']:.4f}")
    else:
        log.print(f"  LLM pipeline:  (not run)")

    code_metrics = None
    if code_path.exists():
        code_metrics = eval_func(data_path, str(code_path))
        log.print(f"  Code pipeline: accuracy = {code_metrics['accuracy']:.4f}")
    else:
        log.print(f"  Code pipeline: (not run)")

    if llm_metrics and code_metrics:
        diff = code_metrics["accuracy"] - llm_metrics["accuracy"]
        log.print(f"  Difference:    {diff:+.4f}")
        if diff >= -0.01:
            log.print("  VERDICT: Code Synthesis SUCCEEDS")
        else:
            log.print(f"  VERDICT: Code Synthesis FAILS (accuracy dropped {abs(diff):.1%})")


def process_scenario(scenario_dir: Path, docetl_bin: str, run_llm: bool = True):
    log.print(f"\n{'='*70}")
    log.print(f"SCENARIO: {scenario_dir.relative_to(scenario_dir.parent.parent)}")
    log.print(f"{'='*70}")

    pipeline = load_pipeline(scenario_dir)
    reduce_ops = find_reduce_ops(pipeline)
    if not reduce_ops:
        log.print("  ERROR: No reduce operations found")
        return

    target_op = reduce_ops[0]
    log.print(f"  Target: '{target_op}'")

    # Step 1: Code Synthesis
    log.print(f"\n--- Step 1: Code Synthesis ---")
    synthesized = run_code_synthesis(scenario_dir, pipeline, target_op)

    os.makedirs(scenario_dir / "output", exist_ok=True)
    code_output = scenario_dir / "output" / "results_code.json"
    llm_output = scenario_dir / "output" / "results_llm.json"

    # Save synthesized pipeline (the only auto-generated yaml)
    code_yaml = scenario_dir / "pipeline_synthesized.yaml"
    synthesized["pipeline"]["output"]["path"] = str(code_output)
    save_pipeline(synthesized, code_yaml)

    # Step 2: Run Code Pipeline
    log.print(f"\n--- Step 2: Run Code Pipeline ($0.00) ---")
    run_pipeline(docetl_bin, code_yaml)

    # Step 3: Run LLM Pipeline (reuse pipeline.yaml, just override output path)
    if run_llm:
        log.print(f"\n--- Step 3: Run LLM Pipeline ---")
        llm_pipeline = deepcopy(pipeline)
        llm_pipeline["pipeline"]["output"]["path"] = str(llm_output)
        llm_tmp = scenario_dir / "_tmp_llm_run.yaml"
        save_pipeline(llm_pipeline, llm_tmp)
        run_pipeline(docetl_bin, llm_tmp)
        llm_tmp.unlink(missing_ok=True)

    # Step 4: Evaluate
    log.print(f"\n--- Evaluation ---")
    evaluate_results(scenario_dir, llm_output, code_output)


def main():
    global log
    base = Path(__file__).parent
    log = Logger(base / "experiment_log.txt")

    docetl_bin = str(base / "docetl" / ".venv" / "bin" / "docetl")

    env_file = base / "docetl" / ".env"
    if env_file.exists():
        from dotenv import load_dotenv
        load_dotenv(env_file)

    if len(sys.argv) < 2:
        print("Usage: python run_code_synthesis.py --all [--no-llm]")
        print("       python run_code_synthesis.py <scenario_dir> [--no-llm]")
        sys.exit(1)

    run_llm = "--no-llm" not in sys.argv
    args = [a for a in sys.argv[1:] if a != "--no-llm"]

    log.print(f"Experiment started: {datetime.now().isoformat()}")
    log.print(f"LLM pipelines: {'enabled' if run_llm else 'disabled'}")

    if args[0] == "--all":
        scenarios = [
            base / "reproduce_moar" / "scenario1_stats_aggregation",
            base / "reproduce_moar" / "scenario2_distinct_collection",
            base / "break_moar" / "scenario1_sarcasm",
            base / "break_moar" / "scenario2_entity_aliases",
        ]
    else:
        scenarios = [base / args[0]]

    for scenario_dir in scenarios:
        if not scenario_dir.exists():
            log.print(f"Skipping {scenario_dir}: not found")
            continue
        process_scenario(scenario_dir, docetl_bin, run_llm)

    log.print(f"\n{'='*70}")
    log.print(f"ALL DONE — {datetime.now().isoformat()}")
    log.print(f"{'='*70}")

    log.save()
    print(f"\nLog saved to: {log.log_path}")


if __name__ == "__main__":
    main()
