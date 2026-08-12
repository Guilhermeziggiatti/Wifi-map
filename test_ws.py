import asyncio
import websockets
import json

async def test_ws():
    uri = 'ws://127.0.0.1:8080/ws/live'
    async with websockets.connect(uri) as ws:
        for i in range(3):
            msg = await ws.recv()
            data = json.loads(msg)
            center = data['grid'][25][25]
            print(f"Msg {i+1}: center={center:.3f}")

asyncio.run(test_ws())