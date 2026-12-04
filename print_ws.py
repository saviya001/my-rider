if __name__ == "__main__":
    with open('ride_sharing_osrm/main.py', 'r', encoding='utf-8') as f:
        code = f.read()

    code = code.replace(
        'await websocket.accept()\n        self.active_connections[driver_id] = websocket',
        'await websocket.accept()\n        self.active_connections[driver_id] = websocket\n        print(f"Driver {driver_id} connected!")'
    )
    code = code.replace(
        'if driver_id in self.active_connections:\n            del self.active_connections[driver_id]',
        'if driver_id in self.active_connections:\n            del self.active_connections[driver_id]\n            print(f"Driver {driver_id} disconnected!")'
    )

    with open('ride_sharing_osrm/main.py', 'w', encoding='utf-8') as f:
        f.write(code)
