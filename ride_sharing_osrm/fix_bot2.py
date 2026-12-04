if __name__ == "__main__":
    with open('bot.py', 'r', encoding='utf-8') as f:
        text = f.read()

    handlers = '''
    @dp.callback_query(F.data.startswith("cancel_"))
    async def handle_cancel_ride(call: types.CallbackQuery, bot: Bot):
        ride_id = call.data.split("_")[1]
        url = f"http://127.0.0.1:8000/cancel_ride/"
        async with aiohttp.ClientSession() as session:
            await session.post(url, json={"ride_id": int(ride_id), "driver_id": "passenger"})
        await call.message.edit_text("Ride request cancelled.")

    @dp.callback_query(F.data.startswith("retry_"))
    async def handle_retry_ride(call: types.CallbackQuery, bot: Bot):
        parts = call.data.split("_")
        ride_id = parts[1]
        retry_count = int(parts[2]) if len(parts) > 2 else 0
        url = f"http://127.0.0.1:8000/ride/retry"
        async with aiohttp.ClientSession() as session:
            await session.post(url, json={"ride_id": int(ride_id), "add_fare": 0.0})
        await call.message.edit_text("Retrying to find a driver...")
        asyncio.create_task(check_ride_timeout(call.message, ride_id, bot, retry_count=retry_count+1))

    @dp.callback_query(F.data.startswith("bump_"))
    async def handle_bump_fare(call: types.CallbackQuery, bot: Bot):
        parts = call.data.split("_")
        ride_id = parts[1]
        add_fare = float(parts[2])
        url = f"http://127.0.0.1:8000/ride/retry"
        async with aiohttp.ClientSession() as session:
            await session.post(url, json={"ride_id": int(ride_id), "add_fare": add_fare})
        await call.message.edit_text(f"Fare increased by Rs {add_fare}! Retrying...")
        asyncio.create_task(check_ride_timeout(call.message, ride_id, bot, retry_count=2))

    class CustomFareState(StatesGroup):
        waiting_for_fare = State()
        ride_id = 0

    @dp.callback_query(F.data.startswith("custom_"))
    async def handle_custom_fare(call: types.CallbackQuery, state: FSMContext, bot: Bot):
        ride_id = call.data.split("_")[1]
        await state.update_data(ride_id=ride_id, msg_id=call.message.message_id)
        await state.set_state(CustomFareState.waiting_for_fare)
        await call.message.edit_text("Please enter the amount you want to add to the fare (e.g., 100):")

    @dp.message(CustomFareState.waiting_for_fare)
    async def process_custom_fare(message: types.Message, state: FSMContext, bot: Bot):
        try:
            add_fare = float(message.text)
            data = await state.get_data()
            ride_id = data.get("ride_id")

            url = f"http://127.0.0.1:8000/ride/retry"
            async with aiohttp.ClientSession() as session:
                await session.post(url, json={"ride_id": int(ride_id), "add_fare": add_fare})

            await message.reply(f"Fare increased by Rs {add_fare}! Retrying...")
            asyncio.create_task(check_ride_timeout(message, ride_id, bot, retry_count=2))
            await state.clear()
        except ValueError:
            await message.reply("Please enter a valid number.")
    '''
    if 'handle_cancel_ride' not in text:
        text += handlers
        with open('bot.py', 'w', encoding='utf-8') as f:
            f.write(text)
