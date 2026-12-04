if __name__ == "__main__":
    import requests, time
    res = requests.post('http://127.0.0.1:8000/request_ride/', json={'pickup_lat': 6.927, 'pickup_lon': 79.963, 'pickup_name': 'A', 'dropoff_lat': 6.930, 'dropoff_lon': 79.965, 'dropoff_name': 'B', 'vehicle_type': 'Bike', 'passenger_id': '1'})
    print(res.json())
