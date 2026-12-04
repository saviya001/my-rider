if __name__ == "__main__":
    with open('bot.py', 'r', encoding='utf-8') as f:
        text = f.read()

    # Let's completely replace the SOS block with a clean one up to check_ride_timeout.
    # First, let's find the start of handle_sos.
    start_idx = text.find('@dp.callback_query(F.data.startswith("sos_"))')
    end_idx = text.find('async def check_ride_timeout')

    if start_idx != -1 and end_idx != -1:
        old_block = text[start_idx:end_idx]

        new_block = '''@dp.callback_query(F.data.startswith("sos_"))
    async def handle_sos(call: types.CallbackQuery, bot: Bot):
        try:
            ride_id = call.data.split("_")[1]
            user_id = str(call.from_user.id)

            # Fetch SOS details
            sos_info = {}
            async with aiohttp.ClientSession() as session:
                async with session.get(f"http://127.0.0.1:8000/get_sos_details/{ride_id}") as resp:
                    data = await resp.json()
                    if data.get("status") == "success":
                        sos_info = data

            safety_number = sos_info.get("safety_number", "N/A")

            # Build the shareable text
            import urllib.parse
            text = f"?? EMERGENCY: I am in a VFI Ride. My ride ID is {ride_id}."
            await call.message.answer(f"Share this info: {text}")

            await call.message.answer_contact(phone_number="119", first_name="?? Police (Emergency)")
            if safety_number and safety_number != "N/A":
                await call.message.answer_contact(phone_number=safety_number, first_name="??? My Safety Contact")

            await call.answer()
        except Exception as e:
            print("SOS Error:", e)

    '''

        text = text[:start_idx] + new_block + text[end_idx:]
        with open('bot.py', 'w', encoding='utf-8') as f:
            f.write(text)
        print("Fixed SOS")
    else:
        print("Could not find bounds")
