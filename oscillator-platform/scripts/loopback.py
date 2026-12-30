"""Loopback-only TCP bridge to the lab Service. Survives application pod turnover."""
import asyncio
import ipaddress
import sys

node = ipaddress.IPv4Address(sys.argv[1])
if not node.is_private:
    raise ValueError("Expected the lab's private Docker network address")


async def relay(src, dst):
    try:
        while data := await asyncio.wait_for(src.read(65536), timeout=90):
            dst.write(data)
            await dst.drain()
    finally:
        if not dst.is_closing():
            dst.write_eof()


async def handle(reader, writer):
    upstream = None
    try:
        back, upstream = await asyncio.wait_for(asyncio.open_connection(str(node),writer.get_extra_info('sockname')[1]+13300),timeout=5)
        async with asyncio.TaskGroup() as group:
            group.create_task(relay(reader,upstream))
            group.create_task(relay(back,writer))
    except* (TimeoutError, OSError):
        pass
    finally:
        writer.close()
        if upstream:
            upstream.close()


async def main():
    ports = range(18515,18519) if sys.argv[2:] == ["monitor"] else [18514]
    async with asyncio.TaskGroup() as group:
        for port in ports:
            server = await asyncio.start_server(handle, "127.0.0.1", port)
            group.create_task(server.serve_forever())


asyncio.run(main())
