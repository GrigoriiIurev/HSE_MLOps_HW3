import asyncio
import os
import sys
from pathlib import Path

import httpx

from hw3.config import settings
from evaluation.artifacts import results_dir


class EvaluationRuntime:
    def __init__(self):
        self.process = None
        self.log = None

    async def start(self):
        if settings.qdrant_url != "http://localhost:6335":
            raise RuntimeError("Invalid evaluation environment")

        results_dir().mkdir(parents=True, exist_ok=True)
        self.log = (results_dir() / "agent_eval.log").open("a")

        self.process = await asyncio.create_subprocess_exec(
            sys.executable,
            "-m",
            "uvicorn",
            "hw3.agent.main:app",
            "--port",
            "8100",
            stdout=self.log,
            stderr=self.log,
            env={
                **os.environ,
                "EVAL_FAULTS": "1",
            },
        )

        try:
            async with httpx.AsyncClient(timeout=2) as client:
                for _ in range(120):
                    if self.process.returncode is not None:
                        raise RuntimeError("Agent process exited")

                    try:
                        response = await client.get("http://localhost:8100/health")

                        if response.status_code == 200:
                            return

                    except httpx.RequestError:
                        pass

                    await asyncio.sleep(0.5)

            raise RuntimeError("Agent startup timeout")

        except BaseException:
            await self.stop()
            raise

    async def stop(self):
        if self.process is not None:
            if self.process.returncode is None:
                self.process.terminate()

                try:
                    await asyncio.wait_for(
                        self.process.wait(),
                        timeout=15,
                    )

                except TimeoutError:
                    self.process.kill()
                    await self.process.wait()

            self.process = None

        if self.log is not None:
            self.log.close()
            self.log = None

    async def restart(self):
        await self.stop()
        await self.start()
