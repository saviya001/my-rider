if __name__ == "__main__":
    with open('bot.py', 'r', encoding='utf-8') as f:
        text = f.read()

    text = text.replace('                  asyncio.create_task(check_ride_timeout(call.message, ride_id, call.bot))', '                asyncio.create_task(check_ride_timeout(call.message, ride_id, bot))')

    with open('bot.py', 'w', encoding='utf-8') as f:
        f.write(text)
