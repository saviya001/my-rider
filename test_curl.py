if __name__ == "__main__":
    import requests
    res = requests.get('http://127.0.0.1:8000/get_pending_ride/10000001')
    print(res.json())
