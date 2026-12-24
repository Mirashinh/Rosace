"""The background queue: one model at a time, with live progress."""

from __future__ import annotations

import asyncio
import json
import logging
import shutil
import sys
import time
import uuid
from collections.abc import AsyncIterator
from contextlib import suppress

from ..config import Settings
from ..db import Database
from ..library import Library
from ..models.base import AnalysisKind
from ..models.registry import DEFAULT_MODEL, MODELS, get_spec
from ..schemas import AnalyzeRequest, Job, ModelRun
from .store import AnalysisStore, cache_key

log = logging.getLogger("guitar_ai.jobs")
WORKER = [sys.executable, "-m", "guitar_ai.analysis.worker"]


class JobManager:
    def __init__(self, settings: Settings, db: Database, library: Library, store: AnalysisStore):
        self.settings, self.db, self.library, self.store = settings, db, library, store
        self.worker_command = WORKER
        self._queue: asyncio.Queue[str] = asyncio.Queue()
        self._forced: set[str] = set()
        self._process: tuple[str, asyncio.subprocess.Process] | None = None
        self._cancelled: set[str] = set()
        self._subscribers: set[asyncio.Queue[Job]] = set()
        self._task: asyncio.Task | None = None

    # -- lifecycle ---------------------------------------------------------

    def start(self) -> None:
        with self.db.connect() as db:
            db.execute(
                "UPDATE jobs SET status = 'failed', finished_at = ?, stage = NULL, progress = NULL,"
                " error = 'Interrupted because GuitarAI was closed. Run it again.'"
                " WHERE status IN ('queued', 'running')",
                (time.time(),),
            )
        self._task = asyncio.create_task(self._run_forever())

    async def stop(self) -> None:
        if self._task:
            self._task.cancel()
            with suppress(asyncio.CancelledError):
                await self._task

    # -- public API --------------------------------------------------------

    def submit(self, song_id: str, request: AnalyzeRequest) -> list[Job]:
        source_hash = self.library.source_hash(song_id)
        plan = []
        for kind in dict.fromkeys(request.kinds):
            spec = get_spec(request.models.get(kind) or self._chosen_model(song_id, kind))
            if spec.kind != kind:
                raise ValueError(f"{spec.name} cannot analyze {kind}")
            plan.append((kind, spec))

        jobs = []
        for kind, spec in plan:
            if running := self._unfinished(song_id, kind):
                jobs.append(running)
                continue
            job = Job(
                id=uuid.uuid4().hex,
                song_id=song_id,
                kind=kind,
                model_id=spec.id,
                status="queued",
                created_at=time.time(),
            )
            cached = None if request.force else self.store.find(cache_key(spec, source_hash))
            if cached:
                self.store.activate(song_id, kind, cached)
                job = job.model_copy(
                    update={"status": "done", "from_cache": True, "finished_at": time.time()}
                )
            with self.db.connect() as db:
                fields = job.model_dump()
                db.execute(
                    f"INSERT INTO jobs ({', '.join(fields)}) VALUES"
                    f" ({', '.join('?' * len(fields))})",
                    tuple(fields.values()),
                )
            self._publish(job)
            if not cached:
                if request.force:
                    self._forced.add(job.id)
                self._queue.put_nowait(job.id)
            jobs.append(job)
        return jobs

    def latest(self, song_id: str) -> list[Job]:
        """The most recent job of each kind."""
        with self.db.connect() as db:
            rows = db.execute(
                "SELECT * FROM jobs WHERE song_id = ? ORDER BY created_at", (song_id,)
            ).fetchall()
        return list({row["kind"]: Job(**dict(row)) for row in rows}.values())

    def cancel(self, job_id: str) -> Job:
        job = self._get(job_id)
        if job.status not in ("queued", "running"):
            return job
        self._cancelled.add(job_id)
        if self._process and self._process[0] == job_id:
            with suppress(ProcessLookupError):
                self._process[1].kill()
        return self._finish(job_id, "cancelled")

    def cancel_song(self, song_id: str) -> None:
        for job in self.latest(song_id):
            self.cancel(job.id)

    async def events(self) -> AsyncIterator[Job]:
        queue: asyncio.Queue[Job] = asyncio.Queue()
        self._subscribers.add(queue)
        try:
            while True:
                yield await queue.get()
        finally:
            self._subscribers.discard(queue)

    # -- internals ---------------------------------------------------------

    def _get(self, job_id: str) -> Job:
        with self.db.connect() as db:
            row = db.execute("SELECT * FROM jobs WHERE id = ?", (job_id,)).fetchone()
        if not row:
            raise LookupError("Job not found")
        return Job(**dict(row))

    def _chosen_model(self, song_id: str, kind: AnalysisKind) -> str:
        """The model whose result the song shows, so running again never switches model."""
        current = self.store.active_model(song_id, kind)
        return current if current in MODELS else DEFAULT_MODEL[kind]

    def _unfinished(self, song_id: str, kind: AnalysisKind) -> Job | None:
        jobs = [j for j in self.latest(song_id) if j.kind == kind]
        return next((j for j in jobs if j.status in ("queued", "running")), None)

    def _update(self, job_id: str, **fields) -> Job:
        with self.db.connect() as db:
            db.execute(
                f"UPDATE jobs SET {', '.join(f'{f} = ?' for f in fields)} WHERE id = ?",
                (*fields.values(), job_id),
            )
        job = self._get(job_id)
        self._publish(job)
        return job

    def _finish(self, job_id: str, status: str, error: str | None = None) -> Job:
        return self._update(
            job_id, status=status, error=error, stage=None, progress=None, finished_at=time.time()
        )

    def _publish(self, job: Job) -> None:
        for queue in self._subscribers:
            queue.put_nowait(job)

    async def _run_forever(self) -> None:
        while True:
            job_id = await self._queue.get()
            if job_id in self._cancelled:
                continue
            try:
                await self._run(self._get(job_id))
            except LookupError:
                pass  # the song was deleted while the job waited
            except Exception as error:  # the queue must survive anything
                log.exception("Job %s failed", job_id)
                if job_id not in self._cancelled:
                    with suppress(LookupError):
                        self._finish(job_id, "failed", f"Unexpected problem: {error}")

    async def _run(self, job: Job) -> None:
        spec = get_spec(job.model_id)
        source_hash = self.library.source_hash(job.song_id)
        key = cache_key(spec, source_hash)
        if job.id not in self._forced and (cached := self.store.find(key)):
            self.store.activate(job.song_id, job.kind, cached)
            self._update(job.id, from_cache=True)
            self._finish(job.id, "done")
            return

        self._update(job.id, status="running", stage="Starting", progress=None)
        folder = self.store.folder(job.id)  # a run is named after the job that made it
        folder.mkdir(parents=True)
        try:
            outcome = await self._call_worker(job, folder)
            if job.id in self._cancelled:
                raise asyncio.CancelledError
            if outcome.get("event") != "done":
                message = outcome.get("message") or f"{spec.name} stopped unexpectedly."
                shutil.rmtree(folder, ignore_errors=True)
                self._finish(job.id, "failed", message)
                return
            run = ModelRun(
                id=job.id,
                model_id=spec.id,
                model_name=spec.name,
                model_version=spec.version,
                adapter_version=spec.adapter_version,
                checkpoint_sha256=spec.weights.sha256,
                device=spec.device,
                created_at=time.time(),
                **{k: v for k, v in outcome.items() if k != "event"},
            )
            self.store.record(run, key, source_hash, job.kind)
            self.store.activate(job.song_id, job.kind, run.id)
            self._finish(job.id, "done")
        except asyncio.CancelledError:
            shutil.rmtree(folder, ignore_errors=True)
            if job.id not in self._cancelled:
                raise  # the app is shutting down
        except Exception:
            shutil.rmtree(folder, ignore_errors=True)
            raise

    async def _call_worker(self, job: Job, folder) -> dict:
        process = await asyncio.create_subprocess_exec(
            *self.worker_command,
            stdin=asyncio.subprocess.PIPE,
            stdout=asyncio.subprocess.PIPE,
        )
        self._process = (job.id, process)
        if job.id in self._cancelled:  # cancelled while the process was starting
            process.kill()
        request = {
            "model_id": job.model_id,
            "audio": str(self.library.audio_path(job.song_id)),
            "folder": str(folder),
            "weights_dir": str(self.settings.weights_dir),
            "offline": self.settings.offline,
        }
        outcome: dict = {}
        try:
            with suppress(BrokenPipeError, ConnectionResetError):
                process.stdin.write(json.dumps(request).encode() + b"\n")
                await process.stdin.drain()
                process.stdin.close()
            async for line in process.stdout:
                message = json.loads(line)
                if message["event"] != "progress":
                    outcome = message
                elif job.id not in self._cancelled:
                    self._update(job.id, stage=message["stage"], progress=message["fraction"])
            await process.wait()
        finally:
            self._process = None
            if process.returncode is None:
                process.kill()
                await process.wait()
        return outcome
