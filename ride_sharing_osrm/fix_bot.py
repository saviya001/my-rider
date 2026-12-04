if __name__ == "__main__":
    with open('bot.py', 'r', encoding='utf-8') as f:
        text = f.read()

    import re

    # We need to insert check_ride_timeout at the top
    if 'async def check_ride_timeout' not in text:
        timeout_func = '''
    async def check_ride_timeout(message, ride_id, bot, retry_count=0):
        await asyncio.sleep(30)
        url = f"http://127.0.0.1:8000/ride/{ride_id}"
        async with aiohttp.ClientSession() as session:
            async with session.get(url) as response:
                if response.status == 200:
                    data = await response.json()
                    if data.get("ride_status") == "PENDING":
                        if retry_count == 0:
                            keyboard = types.InlineKeyboardMarkup(inline_keyboard=[
                                [
                                    types.InlineKeyboardButton(text="Yes, try again", callback_data=f"retry_{ride_id}_0"),
                                    types.InlineKeyboardButton(text="Not now", callback_data=f"cancel_{ride_id}")
                                ]
                            ])
                            await bot.send_message(message.chat.id, "No drivers accepted. Try again?", reply_markup=keyboard)
                        else:
                            keyboard = types.InlineKeyboardMarkup(inline_keyboard=[
                                [types.InlineKeyboardButton(text="Increase by Rs 50", callback_data=f"bump_{ride_id}_50")],
                                [types.InlineKeyboardButton(text="Keep current fare", callback_data=f"retry_{ride_id}_1")],
                                [types.InlineKeyboardButton(text="Custom Amount", callback_data=f"custom_{ride_id}")],
                                [types.InlineKeyboardButton(text="Cancel / Not now", callback_data=f"cancel_{ride_id}")]
                            ])
                            await bot.send_message(message.chat.id, "Still no drivers. Would you like to increase the fare to attract a driver?", reply_markup=keyboard)
    '''
        text = text.replace('import urllib.parse\n', 'import urllib.parse\n' + timeout_func)

    # And in request_ride we need to call it!
    if 'asyncio.create_task(check_ride_timeout(call.message, ride_id, call.bot))' not in text:
        text = text.replace('await call.message.edit_text(success_msg, parse_mode="Markdown")', 
                            'await call.message.edit_text(success_msg, parse_mode="Markdown")\n                  asyncio.create_task(check_ride_timeout(call.message, ride_id, call.bot))')

    with open('bot.py', 'w', encoding='utf-8') as f:
        f.write(text)
