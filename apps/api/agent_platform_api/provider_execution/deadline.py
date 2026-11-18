"""One wall-clock network deadline, using stdlib shutdown to interrupt blocked I/O."""

import socket
import threading
import time
from collections.abc import Callable
from typing import TypeVar

_Result = TypeVar("_Result")
_resolver_slot = threading.BoundedSemaphore(1)


class NetworkDeadline:
    def __init__(self, seconds: float) -> None:
        self.expires = time.monotonic() + seconds
        self._lock = threading.Lock()
        self._sockets: list[socket.socket] = []
        self._expired = False
        self._timer = threading.Timer(seconds, self._abort)
        self._timer.daemon = True
        self._timer.start()

    def remaining(self) -> float:
        value = self.expires - time.monotonic()
        if self._expired or value <= 0:
            raise TimeoutError("provider_deadline")
        return value

    def limit(self, expires: float) -> None:
        """Only shorten the shared monotonic deadline, including its I/O watchdog."""
        with self._lock:
            if self._expired:
                raise TimeoutError("provider_deadline")
            if expires >= self.expires:
                return
            self.expires = expires
            self._timer.cancel()
            self._timer = threading.Timer(max(0.0, expires - time.monotonic()), self._abort)
            self._timer.daemon = True
            self._timer.start()
        self.remaining()

    @staticmethod
    def _shutdown(connection: socket.socket) -> None:
        try:
            # SSLSocket.shutdown clears _sslobj *before* shutting down TCP, allowing
            # concurrent sendall to fall back to plaintext. Interrupt the base socket
            # first; never invoke TLS shutdown/unwrap on the watchdog thread.
            socket.socket.shutdown(connection, socket.SHUT_RDWR)
        except OSError:
            pass
        finally:
            connection.close()

    def track(self, connection: socket.socket) -> None:
        with self._lock:
            if self._expired:
                self._shutdown(connection)
                raise TimeoutError("provider_deadline")
            self._sockets.append(connection)
        connection.settimeout(self.remaining())

    def _abort(self) -> None:
        with self._lock:
            self._expired = True
            sockets = tuple(self._sockets)
        for connection in sockets:
            self._shutdown(connection)

    def close(self) -> None:
        self._timer.cancel()

    def resolve(self, operation: Callable[[], _Result]) -> _Result:
        # libc DNS cannot be cancelled portably. One daemon slot bounds retained
        # resolver work; caller deadline still returns, and no key enters this thread.
        # Concurrent calls queue for the single slot within their own deadline.
        if not _resolver_slot.acquire(timeout=self.remaining()):
            raise TimeoutError("provider_deadline")
        done = threading.Event()
        result: list[_Result] = []

        def run() -> None:
            try:
                result.append(operation())
            except Exception:
                pass
            finally:
                _resolver_slot.release()
                done.set()

        threading.Thread(target=run, daemon=True, name="bounded-provider-dns").start()
        if not done.wait(self.remaining()):
            raise TimeoutError("provider_deadline")
        self.remaining()
        if not result:
            raise OSError("provider_dns_unavailable")
        return result[0]
