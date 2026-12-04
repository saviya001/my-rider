if __name__ == "__main__":
    import urllib.request
    from urllib.error import HTTPError
    try:
        resp = urllib.request.urlopen('http://127.0.0.1:8000/calculate_fare/?start_lat=7.5&start_lon=80.1&end_lat=7.6&end_lon=80.2&vehicle_type=tuk')
        print(resp.read().decode())
    except HTTPError as e:
        print(e.read().decode())
