import os

if __name__ == "__main__":
    import re

    with open('main.py', 'r', encoding='utf-8') as f:
        text = f.read()

    new_endpoint = '''
    @app.post("/toggle_waiting/")
    async def toggle_waiting(req: dict, db: Session = Depends(get_db)):
        ride_id = req.get("ride_id")
        is_waiting = req.get("is_waiting")

        ride = db.query(models.Ride).filter(models.Ride.id == ride_id).first()
        if not ride:
            raise HTTPException(status_code=404, detail="Ride not found")

        BOT_TOKEN = os.getenv("TELEGRAM_BOT_TOKEN", "")
        url = f"https://api.telegram.org/bot{BOT_TOKEN}/sendMessage"

        status_text = "???? waiting time on (Waiting time started)" if is_waiting else "???? waiting time off (Waiting time ended)"
        requests.post(url, json={"chat_id": ride.passenger_id, "text": status_text})

        return {"status": "success"}

    '''

    # Add it before start_ride
    text = text.replace('@app.post("/start_ride/")', new_endpoint + '\n@app.post("/start_ride/")')

    with open('main.py', 'w', encoding='utf-8') as f:
        f.write(text)
    print("Added toggle_waiting endpoint")
