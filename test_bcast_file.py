if __name__ == "__main__":
    with open('ride_sharing_osrm/main.py', 'r', encoding='utf-8') as f:
        code = f.read()

    code = code.replace(
        'print(f"Broadcasting to {manager.active_connections.keys()}", flush=True)',
        'with open("bcast_log.txt", "a") as lf: lf.write(f"BCAST to: {list(manager.active_connections.keys())}\\n")\n    print(f"Broadcasting to {manager.active_connections.keys()}", flush=True)'
    )
    code = code.replace(
        'print(f"Driver {driver_id} connected!", flush=True)',
        'with open("bcast_log.txt", "a") as lf: lf.write(f"Driver connected: {driver_id}\\n")\n        print(f"Driver {driver_id} connected!", flush=True)'
    )

    with open('ride_sharing_osrm/main.py', 'w', encoding='utf-8') as f:
        f.write(code)
