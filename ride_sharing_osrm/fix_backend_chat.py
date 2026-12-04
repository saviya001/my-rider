if __name__ == "__main__":
    import re

    with open('main.py', 'r', encoding='utf-8') as f:
        text = f.read()

    text = text.replace('await manager.send_personal_message("refresh_rides", ride.driver_id)', 
                        'await manager.send_personal_message(\'{"type": "chat_message"}\', ride.driver_id)')

    with open('main.py', 'w', encoding='utf-8') as f:
        f.write(text)
    print("Fixed backend chat websocket")
