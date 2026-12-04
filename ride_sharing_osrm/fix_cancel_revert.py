if __name__ == "__main__":
    import re

    with open('bot.py', 'r', encoding='utf-8') as f:
        text = f.read()

    pattern = r'# Removed cancellation restriction\s+await state\.update_data'

    replacement = '''if ride_status == "ON_TRIP" or actual_distance > 1.0:
                              await message.answer("?? ??????? ??? ????? ?? ??? ?????? ?? 1km ?? ??? ????? ??? ?????? ??? ?????? ?? ?????. (Cannot cancel as the driver has started the trip or travelled more than 1km).")
                              return
                          await state.update_data'''

    if re.search(pattern, text):
        text = re.sub(pattern, replacement, text)
        with open('bot.py', 'w', encoding='utf-8') as f:
            f.write(text)
        print("Successfully reverted bot.py restriction")
    else:
        print("Pattern not found")

