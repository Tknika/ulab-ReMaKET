"""Servidores SMTP de pruebas en un hilo, para ejercitar el transporte real."""

import socket
import threading
import time
from collections.abc import Iterator
from contextlib import contextmanager


class FakeSmtpServer:
    """Escucha en localhost y atiende cada conexión con ``behaviour``.

    - ``silent``: acepta la conexión y no dice nada (relay colgado).
    - ``slow``: contesta bien, pero espera ``delay`` segundos antes de cada
      respuesta (relay saturado o *tarpitting*).
    - ``no_quit``: contesta bien a todo menos al QUIT, que deja sin respuesta.
    - ``tls_hang``: ofrece STARTTLS, lo acepta y no completa el saludo TLS.
    """

    def __init__(self, behaviour: str, delay: float = 0.0) -> None:
        self.behaviour = behaviour
        self.delay = delay
        self.commands: list[str] = []
        self._listener = socket.create_server(("127.0.0.1", 0))
        self.port: int = self._listener.getsockname()[1]
        self._stop = threading.Event()
        self._conns: list[socket.socket] = []
        self._thread = threading.Thread(target=self._serve, daemon=True)

    def start(self) -> None:
        self._thread.start()

    def stop(self) -> None:
        self._stop.set()
        self._listener.close()
        for conn in self._conns:
            conn.close()
        self._thread.join(timeout=5)

    def _serve(self) -> None:
        self._listener.settimeout(0.1)
        while not self._stop.is_set():
            try:
                conn, _ = self._listener.accept()
            except (TimeoutError, OSError):
                continue
            self._conns.append(conn)
            threading.Thread(target=self._handle, args=(conn,), daemon=True).start()

    def _reply(self, conn: socket.socket, line: str) -> None:
        if self.delay:
            time.sleep(self.delay)
        conn.sendall(f"{line}\r\n".encode())

    def _handle(self, conn: socket.socket) -> None:
        if self.behaviour == "silent":
            self._stop.wait()
            return
        try:
            self._reply(conn, "220 fake ESMTP")
            reader = conn.makefile("rb")
            in_data = False
            for raw in reader:
                line = raw.decode().rstrip("\r\n")
                if in_data:
                    if line == ".":
                        in_data = False
                        self._reply(conn, "250 OK")
                    continue
                verb = line.split(" ", 1)[0].upper()
                self.commands.append(verb)
                if verb == "EHLO":
                    if self.behaviour == "tls_hang":
                        self._reply(conn, "250-fake\r\n250 STARTTLS")
                    else:
                        self._reply(conn, "250 fake")
                elif verb == "STARTTLS":
                    self._reply(conn, "220 Ready to start TLS")
                    self._stop.wait()
                    return
                elif verb == "DATA":
                    in_data = True
                    self._reply(conn, "354 End data with <CR><LF>.<CR><LF>")
                elif verb == "QUIT":
                    if self.behaviour == "no_quit":
                        self._stop.wait()
                        return
                    self._reply(conn, "221 Bye")
                    return
                else:
                    self._reply(conn, "250 OK")
        except OSError:
            return


@contextmanager
def fake_smtp(behaviour: str, delay: float = 0.0) -> Iterator[FakeSmtpServer]:
    server = FakeSmtpServer(behaviour, delay)
    server.start()
    try:
        yield server
    finally:
        server.stop()
