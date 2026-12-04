if __name__ == "__main__":
    with open('main.py', 'r', encoding='utf-8') as f:
        text = f.read()

    import re

    if 'def get_ride_status_endpoint' not in text:
        new_endpoint = '''
    @app.get("/ride/{ride_id}")
    def get_ride_status_endpoint(ride_id: int, db: Session = Depends(get_db)):
        ride = db.query(models.Ride).filter(models.Ride.id == ride_id).first()
        if not ride:
            raise HTTPException(status_code=404, detail="Ride not found")
        return {"status": "success", "ride_status": ride.status}
    '''
        text += new_endpoint

    with open('main.py', 'w', encoding='utf-8') as f:
        f.write(text)
