if __name__ == "__main__":
    with open('ride_sharing_osrm/main.py', 'r', encoding='utf-8') as f:
        code = f.read()

    code = code.replace(
        'await manager.broadcast(json.dumps({"type": "new_ride_request"}))',
        'print(f"Broadcasting to {manager.active_connections.keys()}")\n    await manager.broadcast(json.dumps({"type": "new_ride_request"}))'
    )

    with open('ride_sharing_osrm/main.py', 'w', encoding='utf-8') as f:
        f.write(code)
