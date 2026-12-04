if __name__ == "__main__":
    import requests
    import sqlite3
    conn=sqlite3.connect('ride_sharing_osrm/rides.db'); cur=conn.cursor(); cur.execute('SELECT pickup_lat, pickup_lon FROM rides WHERE id=28'); lat, lon = cur.fetchone(); print(lat, lon)

    res = requests.get(f'http://127.0.0.1:8000/get_pending_ride/10000001')
    print(res.json())
