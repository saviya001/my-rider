if __name__ == "__main__":
    import re
    with open('bot.py', 'r', encoding='utf-8') as f:
        lines = f.readlines()

    for i, line in enumerate(lines):
        if 'await state.update_data(cancel_ride_id=ride_id)' in line:
            # replace leading whitespace with exactly 20 spaces
            lines[i] = ' ' * 20 + 'await state.update_data(cancel_ride_id=ride_id)\n'
        elif 'await message.answer("??' in line:
            lines[i] = ' ' * 24 + 'await message.answer("Cannot cancel as the driver has started the trip or travelled more than 1km.")\n'
        elif 'return\n' in line and 'if ride_status == "ON_TRIP"' in lines[i-2]:
            lines[i] = ' ' * 24 + 'return\n'

    with open('bot.py', 'w', encoding='utf-8') as f:
        f.writelines(lines)
    print("bot.py indentation fixed")
