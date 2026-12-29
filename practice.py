"""Disposable, staff-only simulations. No live database path or exports."""
import asyncio
from contextlib import contextmanager
from datetime import datetime
from tempfile import TemporaryDirectory
from threading import Lock

from database import Journal, ROOT, UTC, zone
from prologue import EXAMPLE, import_records


class PracticeJournal(Journal):
    def __init__(self, owner, month, timezone, grace):
        date = datetime(2027, month, 15, 12, tzinfo=zone(timezone)).astimezone(UTC)
        self.practice_owner = owner
        self._folder = TemporaryDirectory(prefix="haven-practice-")
        self._lock = Lock()
        self.closed = False
        self.timer = None
        super().__init__(self._folder.name + "/practice.db", timezone, grace, clock=lambda: date)
        try:
            self.init()
            self.sign_off(2027, ROOT / "challenges-2027.csv")
            import_records(self, {owner: dict(enumerate(EXAMPLE, 1))}, apply=True)
        except Exception:
            self.close()
            raise

    @contextmanager
    def connect(self, write=False):
        # Do not remove a file while a submission is being written on a worker.
        with self._lock:
            if self.closed:
                raise ValueError("This test has ended. Run /test start again.")
            with super().connect(write) as connection:
                yield connection

    def close(self):
        with self._lock:
            self.closed = True
            self._folder.cleanup()


class Sessions:
    def __init__(self):
        self.active = {}

    async def start(self, owner, month, timezone, grace):
        session = await asyncio.to_thread(PracticeJournal, owner, month, timezone, grace)
        previous = self.active.get(owner)
        self.active[owner] = session
        self.touch(session)
        if previous:
            previous.timer.cancel()
            await asyncio.to_thread(previous.close)
        return session

    def touch(self, session):
        if session.timer:
            session.timer.cancel()
        session.timer = asyncio.get_running_loop().call_later(
            1800, lambda: asyncio.create_task(self.end(session.practice_owner, session)))

    def get(self, owner):
        session = self.active.get(owner)
        if session is None:
            raise ValueError("Start a private session with /test start first.")
        self.touch(session)
        return session

    async def end(self, owner, expected=None):
        session = self.active.get(owner)
        if not session or (expected is not None and session is not expected):
            return False
        self.active.pop(owner)
        session.timer.cancel()
        await asyncio.to_thread(session.close)
        return True
