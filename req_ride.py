if __name__ == "__main__":
    import requests, json
    res = requests.post('http://127.0.0.1:8000/request_ride/', json={'passenger_id':'111','pickup_lat':6.9,'pickup_lon':79.9,'pickup_name':'Test','dropoff_lat':6.91,'dropoff_lon':79.91,'dropoff_name':'Test2','vehicle_type':'bike'})
    print(res.text)
