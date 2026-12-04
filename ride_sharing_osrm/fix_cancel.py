if __name__ == "__main__":
    import re

    with open('bot.py', 'r', encoding='utf-8') as f:
        text = f.read()

    pattern = r'if ride_status == "ON_TRIP" or actual_distance > 1\.0:[\s\S]*?return\s+await state\.update_data'

    replacement = '''# Removed cancellation restriction
                          await state.update_data'''

    if re.search(pattern, text):
        text = re.sub(pattern, replacement, text)
        with open('bot.py', 'w', encoding='utf-8') as f:
            f.write(text)
        print("Successfully patched bot.py")
    else:
        print("Pattern not found")

