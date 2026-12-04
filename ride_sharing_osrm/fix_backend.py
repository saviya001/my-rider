if __name__ == "__main__":
    import re

    with open('main.py', 'r', encoding='utf-8') as f:
        text = f.read()

    # Add BackgroundTasks to imports if not there
    if 'BackgroundTasks' not in text:
        text = text.replace('from fastapi import FastAPI, Depends, HTTPException, WebSocket, WebSocketDisconnect, Request', 
                            'from fastapi import FastAPI, Depends, HTTPException, WebSocket, WebSocketDisconnect, Request, BackgroundTasks')

    old_accept = '''async def accept_ride(req: schemas.RideAccept, db: Session = Depends(get_db)):'''
    new_accept = '''def send_telegram_notifications_bg(BOT_TOKEN, ride_passenger_id, driver_lat, driver_lon, message_text, driver_pic_url, db, ride_id):
        try:
            import requests
            import os

            # 1. Send Message / Photo
            if driver_pic_url:
                url = f"https://api.telegram.org/bot{BOT_TOKEN}/sendPhoto"
                filename = driver_pic_url.split("/")[-1]
                filepath = os.path.join("uploads", filename)

                if os.path.exists(filepath):
                    with open(filepath, 'rb') as photo_file:
                        files = {'photo': photo_file}
                        data = {'chat_id': ride_passenger_id, 'caption': message_text, 'parse_mode': 'Markdown'}
                        requests.post(url, data=data, files=files)
                else:
                    requests.post(url, json={"chat_id": ride_passenger_id, "photo": driver_pic_url, "caption": message_text, "parse_mode": "Markdown"})
            else:
                url = f"https://api.telegram.org/bot{BOT_TOKEN}/sendMessage"
                requests.post(url, json={"chat_id": ride_passenger_id, "text": message_text, "parse_mode": "Markdown"})

            # 2. Send Live Location
            telegram_url_loc = f"https://api.telegram.org/bot{BOT_TOKEN}/sendLocation"
            loc_payload = {
                "chat_id": ride_passenger_id,
                "latitude": driver_lat,
                "longitude": driver_lon,
                "live_period": 3600 # 1 hour
            }
            res = requests.post(telegram_url_loc, json=loc_payload)
            if res.status_code == 200:
                res_data = res.json()
                tracking_msg_id = str(res_data["result"]["message_id"])
                # Update DB (create a new session or use existing if thread-safe)
                from database import SessionLocal
                import models
                with SessionLocal() as bg_db:
                    bg_ride = bg_db.query(models.Ride).filter(models.Ride.id == ride_id).first()
                    if bg_ride:
                        bg_ride.tracking_msg_id = tracking_msg_id
                        bg_db.commit()
        except Exception as e:
            print("Failed to send telegram notification:", e)

    @app.post("/accept_ride/")
    async def accept_ride(req: schemas.RideAccept, background_tasks: BackgroundTasks, db: Session = Depends(get_db)):'''

    text = text.replace(old_accept, new_accept)

    # Now remove the try-catch block from the main thread
    old_block = '''    try:
            if driver and driver.driver_pic_url:
                url = f"https://api.telegram.org/bot{BOT_TOKEN}/sendPhoto"
                filename = driver.driver_pic_url.split("/")[-1]
                filepath = os.path.join(UPLOAD_DIR, filename)

                if os.path.exists(filepath):
                    with open(filepath, 'rb') as photo_file:
                        files = {'photo': photo_file}
                        data = {'chat_id': ride.passenger_id, 'caption': message_text, 'parse_mode': 'Markdown'}
                        requests.post(url, data=data, files=files)
                else:
                    requests.post(url, json={"chat_id": ride.passenger_id, "photo": driver.driver_pic_url, "caption": message_text, "parse_mode": "Markdown"})
            else:
                url = f"https://api.telegram.org/bot{BOT_TOKEN}/sendMessage"
                requests.post(url, json={"chat_id": ride.passenger_id, "text": message_text, "parse_mode": "Markdown"})

            # Send Live Location
            telegram_url_loc = f"https://api.telegram.org/bot{BOT_TOKEN}/sendLocation"
            loc_payload = {
                "chat_id": ride.passenger_id,
                "latitude": driver_lat,
                "longitude": driver_lon,
                "live_period": 3600 # 1 hour
            }
            res = requests.post(telegram_url_loc, json=loc_payload)
            if res.status_code == 200:
                res_data = res.json()
                tracking_msg_id = str(res_data["result"]["message_id"])
                ride.tracking_msg_id = tracking_msg_id
                db.commit()
        except Exception as e:
            print("Failed to send telegram notification:", e)'''

    new_block = '''    background_tasks.add_task(send_telegram_notifications_bg, BOT_TOKEN, ride.passenger_id, driver_lat, driver_lon, message_text, driver.driver_pic_url if driver else None, db, ride.id)'''

    text = text.replace(old_block, new_block)

    # Fix issue where "refresh_rides" is broadcasted directly
    text = text.replace('await manager.broadcast("refresh_rides")', 'await manager.broadcast(json.dumps({"type": "refresh_rides"}))')

    with open('main.py', 'w', encoding='utf-8') as f:
        f.write(text)

    print("Backend fixes applied")
