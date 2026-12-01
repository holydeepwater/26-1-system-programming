
import socket


RESPONSE_SIZE = 8192


class TradingClient:

    def __init__(
        self,
        host="127.0.0.1",
        port=8080,
        timeout=10
    ):
        self.host = host
        self.port = port
        self.timeout = timeout
        self.sock = None

    def connect(self):

        self.sock = socket.create_connection(
            (self.host, self.port),
            timeout=self.timeout
        )

        print(
            f"[CONNECTED] "
            f"{self.host}:{self.port}"
        )

    def receive_response(self):

        chunks = []
        remaining = RESPONSE_SIZE

        while remaining > 0:

            chunk = self.sock.recv(remaining)

            if not chunk:
                raise ConnectionError(
                    "Incomplete server response"
                )

            chunks.append(chunk)
            remaining -= len(chunk)

        response = b"".join(chunks)

        return response.split(
            b"\x00", 1
        )[0].decode("utf-8").strip()

    def command(self, command):

        if self.sock is None:
            raise ConnectionError(
                "Client is not connected"
            )

        if "\n" in command or "\r" in command:
            raise ValueError(
                "Invalid command"
            )

        message = (
            command + "\n"
        ).encode("utf-8")

        if len(message) >= RESPONSE_SIZE:
            raise ValueError("Command too long")

        self.sock.sendall(message)

        if command.strip() == "exit":
            return ""

        return self.receive_response()

    def close(self):

        if self.sock is not None:

            try:
                self.command("exit")
            except OSError:
                pass
            finally:
                self.sock.close()
                self.sock = None

    def __enter__(self):

        self.connect()
        return self

    def __exit__(
        self,
        exc_type,
        exc_value,
        traceback
    ):
        self.close()


if __name__ == "__main__":

    with TradingClient() as client:

        print(client.command("show"))

        print(
            client.command("market status")
        )
