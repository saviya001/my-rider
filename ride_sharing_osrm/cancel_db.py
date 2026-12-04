if __name__ == "__main__":
    import sqlite3
    conn = sqlite3.connect('rides.db')
    cursor = conn.cursor()

    # Get the stuck rides
    cursor.execute('SELECT id, passenger_id, status FROM rides WHERE status NOT IN ("COMPLETED", "CANCELLED")')
    rides = cursor.fetchall()
    print("Stuck rides:", rides)

    if rides:
        for r in rides:
            cursor.execute('UPDATE rides SET status = "CANCELLED" WHERE id = ?', (r[0],))
        conn.commit()
        print("Cancelled stuck rides.")
    else:
        print("No stuck rides found.")

    conn.close()
