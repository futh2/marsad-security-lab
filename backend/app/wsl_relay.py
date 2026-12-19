"""Runs inside WSL and relays loopback TCP to a Windows-side stream helper."""

import argparse
import asyncio


async def pipe(reader, writer):
    try:
        while True:
            chunk = await reader.read(64 * 1024)
            if not chunk:
                break
            writer.write(chunk)
            await writer.drain()
    except (BrokenPipeError, ConnectionError):
        pass
    finally:
        try:
            writer.close()
            await writer.wait_closed()
        except (BrokenPipeError, ConnectionError):
            pass


async def main(args):
    async def handle(client_reader, client_writer):
        process = await asyncio.create_subprocess_exec(
            "python.exe", "-u", args.helper, args.host, str(args.port),
            stdin=asyncio.subprocess.PIPE,
            stdout=asyncio.subprocess.PIPE,
            stderr=asyncio.subprocess.DEVNULL,
        )
        await asyncio.gather(
            pipe(client_reader, process.stdin),
            pipe(process.stdout, client_writer),
        )
        await process.wait()

    server = await asyncio.start_server(handle, "127.0.0.1", 0)
    print(server.sockets[0].getsockname()[1], flush=True)
    async with server:
        await server.serve_forever()


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("--helper", required=True)
    parser.add_argument("--host", required=True)
    parser.add_argument("--port", required=True, type=int)
    asyncio.run(main(parser.parse_args()))

