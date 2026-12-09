import json
import os
import shutil
import subprocess
import sys
import tempfile
from datetime import datetime, timezone
from pathlib import Path
from uuid import uuid4

ROOT = Path(__file__).resolve().parents[1]


def main():
    stamp = (
        datetime.now(timezone.utc).strftime("%Y%m%dT%H%M%SZ") + "-" + uuid4().hex[:6]
    )
    output = ROOT / "results" / "checks" / stamp
    output.mkdir(parents=True)
    trace_output = ROOT / "reports" / "traces" / f"offline_cancel_{stamp}.json"
    work = Path(tempfile.mkdtemp(prefix="hw3-clean-"))
    project = "hw3-check-" + uuid4().hex[:8]
    for name in ["src", "tests", "scripts", "evaluation", "configs", "prompts", "data"]:
        shutil.copytree(
            ROOT / name,
            work / name,
            ignore=shutil.ignore_patterns("__pycache__", "*.pyc"),
        )
    for name in [
        "pyproject.toml",
        "uv.lock",
        "Dockerfile",
        "Makefile",
        "docker-compose.yml",
        "compose.eval.yaml",
    ]:
        shutil.copy2(ROOT / name, work / name)
    (work / ".env").write_text(
        "DATABASE_URL=postgresql+asyncpg://nimbus:audit@localhost:15433/audit\nQDRANT_URL=http://localhost:16335\nSERVICE_URL=http://localhost:18101\nTOKEN_ALICE=audit-alice\nTOKEN_ANTON=audit-anton\nTOKEN_OLGA=audit-olga\nTOKEN_BORIS=audit-boris\nSERVICE_INTERNAL_KEY=audit-internal\nLLM_BASE_URL=http://127.0.0.1:1\n"
    )
    (work / ".env").chmod(0o600)
    compose = work / "compose.yaml"
    compose.write_text(
        'services:\n  postgres:\n    image: postgres:16.6\n    environment:\n      POSTGRES_USER: nimbus\n      POSTGRES_PASSWORD: audit\n      POSTGRES_DB: audit\n    ports: ["127.0.0.1:15433:5432"]\n    healthcheck:\n      test: ["CMD-SHELL", "pg_isready -U nimbus -d audit"]\n      interval: 2s\n      retries: 30\n  qdrant:\n    image: qdrant/qdrant:v1.13.4\n    ports: ["127.0.0.1:16335:6333"]\n'
    )
    env = {
        k: v
        for k, v in os.environ.items()
        if k
        not in {
            "DEEPSEEK_API_KEY",
            "DATABASE_URL",
            "QDRANT_URL",
            "SERVICE_URL",
            "AGENT_CONFIG",
            "LLM_BASE_URL",
        }
        and not k.startswith("TOKEN_")
    }
    env.update(
        SERVICE_INTERNAL_KEY="audit-internal",
        PYTHONPATH=str(work / "src") + os.pathsep + str(work),
        PYTHONDONTWRITEBYTECODE="1",
        HF_HUB_OFFLINE="1",
        TRANSFORMERS_OFFLINE="1",
        OTEL_SDK_DISABLED="true",
        SOURCE_COMMIT=subprocess.check_output(["git", "rev-parse", "HEAD"], cwd=ROOT)
        .decode()
        .strip(),
        SOURCE_DIRTY="true",
    )
    command = ["docker", "compose", "-p", project, "-f", str(compose)]

    def run(args):
        result = subprocess.run(
            args,
            cwd=work,
            env=env,
            text=True,
            check=False,
            stdout=subprocess.PIPE,
            stderr=subprocess.STDOUT,
        )
        print(result.stdout, flush=True)
        with (output / "run.txt").open("a") as file:
            file.write("$ " + " ".join(args) + "\n" + result.stdout + "\n")
        result.check_returncode()

    passed = False
    try:
        run(command + ["up", "-d", "--wait"])
        for module in [
            "hw3.service.init_db",
            "hw3.service.seed",
            "hw3.agent.init_vectors",
            "hw3.agent.init_vectors",
            "hw3.agent.index_knowledge",
        ]:
            run([sys.executable, "-m", module])
        run(
            [
                sys.executable,
                "-m",
                "pytest",
                "-q",
                "-p",
                "no:cacheprovider",
                "--tb=short",
            ]
        )
        run(
            [sys.executable, "scripts/offline_cancel.py", "--output", str(trace_output)]
        )
        passed = True
    finally:
        run(command + ["down", "-v"])
        (output / "summary.json").write_text(
            json.dumps(
                {
                    "passed": passed,
                    "llm_api_key_provided": False,
                    "llm_base_url": "http://127.0.0.1:1",
                    "isolated_project": project,
                    "temporary_workdir": str(work),
                    "trace": str(trace_output) if trace_output.exists() else None,
                },
                indent=2,
            )
        )
    print("Saved:", output)


if __name__ == "__main__":
    main()
