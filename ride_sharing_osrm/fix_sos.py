if __name__ == "__main__":
    with open('bot.py', 'r', encoding='utf-8') as f:
        text = f.read()

    import re

    # Find the SOS handler block and restore the try-except block
    sos_handler_end = '''        # Build the shareable text
            import urllib.parse'''

    # Actually I can just extract check_ride_timeout and place it before @dp.callback_query(F.data.startswith("cancel_"))
    # Because right now it is stuck inside the try block of the previous function.
    # Wait, the previous function was probably a try block, let's see.
