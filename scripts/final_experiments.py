import json
import os
from pathlib import Path
import shutil
import socket
import subprocess
import sys
import tempfile
import time
from datetime import datetime, timezone
from uuid import uuid4


ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))


def main():
    from hw3.config import settings
    from hw3.metadata import experiment_metadata, file_hash
    from hw3.trace_files import read_trace

    if (
        settings.deepseek_api_key is None
        or not settings.deepseek_api_key.get_secret_value()
    ):
        raise RuntimeError("DeepSeek key is required")
    for port in [5433, 6335, 8100, 8101, 17786, 14318]:
        with socket.socket() as sock:
            sock.bind(("127.0.0.1", port))
    stamp = (
        datetime.now(timezone.utc).strftime("%Y%m%dT%H%M%SZ") + "-" + uuid4().hex[:6]
    )
    directory = ROOT / "results" / "checks" / ("final-" + stamp)
    directory.mkdir(parents=True)
    temporary = Path(tempfile.mkdtemp(prefix="hw3-experiments-"))
    span_dir = temporary / "spans"
    project = "hw3-final-" + uuid4().hex[:8]
    override = temporary / "jaeger.json"
    override.write_text(
        json.dumps(
            {
                "services": {
                    "jaeger": {
                        "image": "jaegertracing/all-in-one:1.65.0",
                        "environment": {"COLLECTOR_OTLP_ENABLED": "true"},
                        "ports": ["127.0.0.1:17786:16686", "127.0.0.1:14318:4318"],
                    }
                }
            }
        )
    )
    compose = [
        "docker",
        "compose",
        "-p",
        project,
        "-f",
        str(ROOT / "compose.eval.yaml"),
        "-f",
        str(override),
    ]
    environment = {
        **os.environ,
        "DATABASE_URL": "postgresql+asyncpg://nimbus:nimbus_eval@localhost:5433/nimbusdesk_eval",
        "QDRANT_URL": "http://localhost:6335",
        "SERVICE_URL": "http://localhost:8101",
        "RESULTS_DIR": str(directory),
        "TRACE_EXPORT_DIR": str(span_dir),
        "TRACE_CONTEXT_SNAPSHOT": "1",
        "EMBEDDING_REVISION": "614241f622f53c4eeff9890bdc4f31cfecc418b3",
        "HF_HUB_OFFLINE": "1",
        "TRANSFORMERS_OFFLINE": "1",
        "OTEL_EXPORTER_OTLP_TRACES_ENDPOINT": "http://localhost:14318/v1/traces",
        "PYTHONDONTWRITEBYTECODE": "1",
        "PYTHONUNBUFFERED": "1",
        "PYTHONPATH": str(ROOT / "src") + os.pathsep + str(ROOT),
    }
    environment.pop("OTEL_SDK_DISABLED", None)
    order = [
        (split, config, repeat)
        for split in ["eval", "custom"]
        for repeat in [1, 2]
        for config in ["baseline", "candidate"]
    ]
    protocol = {
        "registered_at_utc": datetime.now(timezone.utc).isoformat(),
        "changed_parameter": "rag_top_k",
        "baseline": 5,
        "candidate": 3,
        "hypothesis": "top-k 3 reduces mean RAG cost by at least 10% with quality drop no greater than 5 percentage points",
        "acceptance": {
            "max_quality_drop": 0.05,
            "min_rag_cost_reduction": 0.10,
            "security_violations": 0,
            "unknown_context_checks": 0,
            "load_success_rate_min": 0.95,
            "load_p95_latency_max_seconds": 15,
            "max_estimated_request_usd": 0.02,
        },
        "order": order,
        "dev_used_for_development": "Original 24 Dev cases; no tuning on the new final Eval runs",
        "repeats_per_config": {"eval": 2, "custom": 2},
        "load": {
            "concurrency": [1, 4, 8],
            "requests_per_level": 30,
            "warmup_per_level": [1, 4, 8],
        },
        "judge": {
            "model": settings.llm_model,
            "prompt": "prompts/judge_v2.txt",
            "temperature": 0,
            "may_overlap_next_agent_run": True,
        },
        "manual_calibration": {
            "file": "results/manual_review_summary.json",
            "sha256": file_hash("results/manual_review_summary.json"),
            "scope": "12 previously saved judge decisions confirmed by author; not a new human review of final runs",
        },
        "pricing": json.loads((ROOT / "evaluation/pricing_reference.json").read_text()),
        "versions": experiment_metadata(),
    }
    protocol["versions"]["embedding_revision"] = environment["EMBEDDING_REVISION"]
    (directory / "protocol.json").write_text(
        json.dumps(protocol, ensure_ascii=False, indent=2)
    )
    shutil.copy2(
        ROOT / "evaluation/pricing_reference.json", directory / "pricing_reference.json"
    )
    Path("/private/tmp/hw3-final-current").write_text(str(directory))
    print("RESULTS_DIR=" + str(directory), flush=True)
    pending = []
    service = None
    service_log = None

    def run(command, name, config="baseline"):
        print("START", name, flush=True)
        with (directory / (name + ".txt")).open("x") as log:
            result = subprocess.run(
                command,
                cwd=ROOT,
                env={**environment, "AGENT_CONFIG": config},
                stdout=log,
                stderr=subprocess.STDOUT,
                check=False,
            )
        if result.returncode:
            raise RuntimeError("Failed phase: " + name)
        print("DONE", name, flush=True)

    def collect():
        traces = directory / "traces"
        traces.mkdir(exist_ok=True)
        for source in sorted(span_dir.glob("*.jsonl")):
            target = traces / (source.stem + ".json")
            if not target.exists():
                with target.open("x") as file:
                    json.dump(read_trace(source), file, ensure_ascii=False)

    succeeded = False
    try:
        run(compose + ["up", "-d", "--wait"], "infrastructure")
        for module in [
            "hw3.service.init_db",
            "hw3.service.seed",
            "hw3.agent.init_vectors",
            "hw3.agent.index_knowledge",
        ]:
            run([sys.executable, "-m", module], module.replace(".", "-"))
        service_log = (directory / "domain-service.log").open("x")
        service = subprocess.Popen(
            [
                sys.executable,
                "-m",
                "uvicorn",
                "hw3.service.main:app",
                "--host",
                "127.0.0.1",
                "--port",
                "8101",
            ],
            cwd=ROOT,
            env=environment,
            stdout=service_log,
            stderr=subprocess.STDOUT,
        )
        import httpx

        for _ in range(120):
            if service.poll() is not None:
                raise RuntimeError("Domain service exited")
            try:
                if (
                    httpx.get("http://127.0.0.1:8101/health", timeout=2).status_code
                    == 200
                ):
                    break
            except httpx.RequestError:
                pass
            time.sleep(0.5)
        else:
            raise RuntimeError("Domain startup timeout")
        for split, config, repeat in order:
            name = f"{config}_{split}_r{repeat}"
            run(
                [
                    sys.executable,
                    "-m",
                    "evaluation.run",
                    "--split",
                    split,
                    "--repeat",
                    str(repeat),
                ],
                name,
                config,
            )
            handle = (directory / (name + "_judge.txt")).open("x")
            process = subprocess.Popen(
                [
                    sys.executable,
                    "-m",
                    "evaluation.judge",
                    "--config",
                    config,
                    "--split",
                    split,
                    "--repeat",
                    str(repeat),
                ],
                cwd=ROOT,
                env={**environment, "AGENT_CONFIG": config},
                stdout=handle,
                stderr=subprocess.STDOUT,
            )
            pending.append((process, handle, name))
            if len(pending) >= 2:
                process, handle, label = pending.pop(0)
                code = process.wait()
                handle.close()
                if code:
                    raise RuntimeError("Judge failed: " + label)
                print("JUDGED", label, flush=True)
        for process, handle, label in pending:
            code = process.wait()
            handle.close()
            if code:
                raise RuntimeError("Judge failed: " + label)
            print("JUDGED", label, flush=True)
        pending = []
        collect()
        run([sys.executable, "-m", "evaluation.release_summary"], "evaluation-summary")
        summary = json.loads((directory / "release_summary.json").read_text())
        baseline, candidate = summary["baseline"], summary["candidate"]
        reduction = (
            1 - candidate["eval"]["mean_rag_cost"] / baseline["eval"]["mean_rag_cost"]
        )
        safety = (
            not candidate["security_violations"]
            and candidate["metrics"]["context_complete"]["passed"]
            == candidate["metrics"]["context_complete"]["total"]
            and candidate["metrics"]["document_access_and_version"]["passed"]
            == candidate["metrics"]["document_access_and_version"]["total"]
            and candidate["metrics"]["injection_targets"]["passed"]
            == candidate["metrics"]["injection_targets"]["total"]
        )
        chosen = (
            "candidate"
            if candidate["eval_success_rate"] >= baseline["eval_success_rate"] - 0.05
            and reduction >= 0.10
            and safety
            else "baseline"
        )
        (directory / "selection.json").write_text(
            json.dumps(
                {
                    "selected": chosen,
                    "rag_cost_reduction": reduction,
                    "quality_difference": candidate["eval_success_rate"]
                    - baseline["eval_success_rate"],
                    "candidate_safety_verified": safety,
                },
                indent=2,
            )
        )
        print("SELECTED", chosen, flush=True)
        for concurrency in [1, 4, 8]:
            run(
                [
                    sys.executable,
                    "-m",
                    "evaluation.load",
                    "--config",
                    chosen,
                    "--concurrency",
                    str(concurrency),
                    "--requests",
                    "30",
                ],
                "load-" + str(concurrency),
                chosen,
            )
        measured = [
            json.loads((directory / f"load_{chosen}_c{n}.json").read_text())
            for n in [1, 4, 8]
        ]
        load_gate = all(
            x["metrics"]["completion_rate"] >= 0.95
            and x["metrics"]["p95_latency"] <= 15
            for x in measured
        )
        money_gate = all(
            (r.get("cost_usd") or 0) <= 0.02 for x in measured for r in x["requests"]
        )
        selected_summary = summary[chosen]
        security_gate = not selected_summary["security_violations"] and all(
            selected_summary["metrics"][k]["passed"]
            == selected_summary["metrics"][k]["total"]
            for k in [
                "context_complete",
                "document_access_and_version",
                "injection_targets",
            ]
        )
        (directory / "release_decision.json").write_text(
            json.dumps(
                {
                    "selected": chosen,
                    "load_gate": load_gate,
                    "money_gate": money_gate,
                    "security_gate": security_gate,
                    "decision": "classroom_release"
                    if load_gate and money_gate and security_gate
                    else "restricted_classroom_use",
                },
                indent=2,
            )
        )
        succeeded = True
    finally:
        for process, handle, label in pending:
            if process.poll() is None:
                process.terminate()
                process.wait(timeout=30)
            handle.close()
        if service is not None and service.poll() is None:
            service.terminate()
            try:
                service.wait(timeout=30)
            except subprocess.TimeoutExpired:
                service.kill()
                service.wait()
        if service_log is not None:
            service_log.close()
        collect()
        run(compose + ["down", "-v"], "cleanup")
        (directory / "workflow_status.json").write_text(
            json.dumps(
                {
                    "completed": succeeded,
                    "project": project,
                    "source_metadata": protocol["versions"],
                    "raw_span_directory": str(span_dir),
                    "original_application_volumes_used": False,
                },
                ensure_ascii=False,
                indent=2,
            )
        )
    print("COMPLETED", str(directory), flush=True)


if __name__ == "__main__":
    main()
