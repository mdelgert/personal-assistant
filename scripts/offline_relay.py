"""The only way out for scripts/test-offline.sh: a socket file that leads to Ollama.

outside: runs on this computer's network and passes the socket file on to Ollama.
inside:  runs without a network, stands in for Ollama there, and prints every name looked up.
"""

import asyncio
import sys
from asyncio import StreamReader, StreamWriter

SOCKET = "/relay/ollama"
OLLAMA = ("127.0.0.1", 11434)


async def copy(source: StreamReader, target: StreamWriter) -> None:
    try:
        while data := await source.read(65536):
            target.write(data)
            await target.drain()
    except ConnectionError:
        pass
    finally:
        target.close()


async def outward(reader: StreamReader, writer: StreamWriter) -> None:
    there, back = await asyncio.open_connection(*OLLAMA)
    await asyncio.gather(copy(reader, back), copy(there, writer))


async def inward(reader: StreamReader, writer: StreamWriter) -> None:
    there, back = await asyncio.open_unix_connection(SOCKET)
    await asyncio.gather(copy(reader, back), copy(there, writer))


class Names(asyncio.DatagramProtocol):
    def datagram_received(self, data: bytes, addr: object) -> None:
        rest, parts = data[12:], list[str]()
        while rest[0]:
            parts.append(rest[1 : rest[0] + 1].decode())
            rest = rest[rest[0] + 1 :]
        print(".".join(parts), flush=True)


async def main(side: str) -> None:
    if side == "outside":
        server = await asyncio.start_unix_server(outward, SOCKET)
    else:
        server = await asyncio.start_server(inward, *OLLAMA)
        await asyncio.get_running_loop().create_datagram_endpoint(Names, ("127.0.0.1", 53))
    await server.serve_forever()


if __name__ == "__main__":
    asyncio.run(main(sys.argv[1]))
