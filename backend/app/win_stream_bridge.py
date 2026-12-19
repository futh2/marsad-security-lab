"""Runs as Windows Python and bridges stdin/stdout to a loopback TCP socket."""

import socket
import sys
import threading
import os


def input_to_socket(connection):
    try:
        while True:
            chunk = os.read(sys.stdin.fileno(), 64 * 1024)
            if not chunk:
                break
            connection.sendall(chunk)
        connection.shutdown(socket.SHUT_WR)
    except (BrokenPipeError, ConnectionError, OSError):
        pass


def socket_to_output(connection):
    try:
        while True:
            chunk = connection.recv(64 * 1024)
            if not chunk:
                break
            sys.stdout.buffer.write(chunk)
            sys.stdout.buffer.flush()
    except (BrokenPipeError, ConnectionError, OSError):
        pass


def main():
    if len(sys.argv) != 3:
        raise SystemExit(2)
    host, raw_port = sys.argv[1:]
    with socket.create_connection((host, int(raw_port)), timeout=10) as connection:
        sender = threading.Thread(target=input_to_socket, args=(connection,), daemon=True)
        receiver = threading.Thread(target=socket_to_output, args=(connection,), daemon=True)
        sender.start()
        receiver.start()
        sender.join()
        receiver.join()


if __name__ == "__main__":
    main()
