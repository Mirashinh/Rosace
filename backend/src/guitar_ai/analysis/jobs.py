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

from pydantic import BaseModel

from ..config import Settings
from ..db import Database
from ..library import Library
from ..models.base import AnalysisKind, ModelSpec
from ..models.registry import DEFAULT_MODEL, MADE_FROM_GUITAR, MODELS, get_spec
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
        self._subscribers: set[asyncio.Queue[BaseModel]] = set()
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
        for kind in self._with_needs(song_id, request.kinds):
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
            # Something made from the guitar has no key until the guitar is there.
            key = self._key(spec, song_id, source_hash)
            waiting = spec.listens_to == "guitar" and any(
                j.kind == "stems" for j in self._open(song_id)
            )
            cached = None if request.force or waiting or not key else self.store.find(key)
            if cached:
                self._activate(song_id, kind, cached)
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
            self.announce(job)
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

    async def events(self) -> AsyncIterator[BaseModel]:
        """Every change, as it happens: jobs, and whatever else was announced."""
        queue: asyncio.Queue[BaseModel] = asyncio.Queue()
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

    def _with_needs(self, song_id: str, kinds: list[AnalysisKind]) -> list[AnalysisKind]:
        """In the order they must run, with whatever they are read from and is not there yet."""
        wanted = set(kinds)
        if "strums" in wanted:  # they are read in bars, and only where the tab has full chords
            wanted |= {k for k in ("beats", "tab") if not self.store.active_key(song_id, k)}
        if wanted & set(MADE_FROM_GUITAR) and not self.store.active_key(song_id, "stems"):
            wanted.add("stems")
        return [kind for kind in DEFAULT_MODEL if kind in wanted]

    def _key(self, spec: ModelSpec, song_id: str, source_hash: str) -> str | None:
        """The cache key now, or None if the guitar it listens to does not exist yet."""
        if spec.listens_to == "recording":
            return cache_key(spec, source_hash)
        guitar = self.store.active_key(song_id, "stems")
        return cache_key(spec, source_hash, (guitar,)) if guitar else None

    def _open(self, song_id: str) -> list[Job]:
        return [job for job in self.latest(song_id) if job.status in ("queued", "running")]

    def _activate(self, song_id: str, kind: AnalysisKind, run_id: str) -> None:
        """Show a result. A tab and strums always belong to the separation the song shows."""
        self.store.activate(song_id, kind, run_id)
        if kind != "stems":
            return
        source_hash = self.library.source_hash(song_id)
        for made_from_guitar in MADE_FROM_GUITAR:
            spec = MODELS[DEFAULT_MODEL[made_from_guitar]]
            if run := self.store.find(self._key(spec, song_id, source_hash)):
                self.store.activate(song_id, made_from_guitar, run)
            else:
                self.store.deactivate(song_id, made_from_guitar)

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
        self.announce(job)
        return job

    def _finish(self, job_id: str, status: str, error: str | None = None) -> Job:
        return self._update(
            job_id, status=status, error=error, stage=None, progress=None, finished_at=time.time()
        )

    def announce(self, change: BaseModel) -> None:
        for queue in self._subscribers:
            queue.put_nowait(change)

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
        key = self._key(spec, job.song_id, source_hash)
        if key is None:
            self._finish(job.id, "failed", "The guitar has to be separated first.")
            return
        if job.id not in self._forced and (cached := self.store.find(key)):
            self._activate(job.song_id, job.kind, cached)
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
            # Another separation may have been chosen meanwhile. The result is kept for later.
            if self._key(spec, job.song_id, source_hash) == key:
                self._activate(job.song_id, job.kind, run.id)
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
        audio = self.library.audio_path(job.song_id)
        if get_spec(job.model_id).listens_to == "guitar":
            audio = self.store.stem_file(job.song_id, "guitar.flac")
        request = {
            "model_id": job.model_id,
            "audio": str(audio),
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
