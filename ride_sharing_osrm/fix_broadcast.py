if __name__ == "__main__":
    import re

    with open('main.py', 'r', encoding='utf-8') as f:
        text = f.read()

    text = text.replace('''await manager.broadcast(json.dumps({"type": "ride_taken", "ride_id": req.ride_id}))''', 
                        '''await manager.broadcast(json.dumps({"type": "ride_taken", "ride_id": req.ride_id, "accepted_by": req.driver_id}))''')

    with open('main.py', 'w', encoding='utf-8') as f:
        f.write(text)

    driver_svc_path = r'C:\Users\SAVINDU\AndroidStudioProjects\MyRidesDriverApp\app\src\main\java\com\myridesdriverapp\service\DriverService.kt'
    with open(driver_svc_path, 'r', encoding='utf-8') as f:
        android_svc = f.read()

    android_svc = android_svc.replace('''val rideId = json.optInt("ride_id", -1)
                            Log.d("DriverService", "Parsed ride_taken for ride_id: ")
                            val intent = Intent(BROADCAST_RIDE_TAKEN).apply {
                                putExtra("ride_id", rideId)
                            }''', 
    '''val rideId = json.optInt("ride_id", -1)
                            val acceptedBy = json.optString("accepted_by", "")
                            Log.d("DriverService", "Parsed ride_taken for ride_id: ")
                            val intent = Intent(BROADCAST_RIDE_TAKEN).apply {
                                putExtra("ride_id", rideId)
                                putExtra("accepted_by", acceptedBy)
                            }''')

    with open(driver_svc_path, 'w', encoding='utf-8') as f:
        f.write(android_svc)

    main_act_path = r'C:\Users\SAVINDU\AndroidStudioProjects\MyRidesDriverApp\app\src\main\java\com\myridesdriverapp\MainActivity.kt'
    with open(main_act_path, 'r', encoding='utf-8') as f:
        android_main = f.read()

    android_main = android_main.replace('''DriverService.BROADCAST_RIDE_TAKEN -> {
                            val rideId = intent.getIntExtra("ride_id", -1)
                            if (ride?.id == rideId) {
                                onRejectRide() // Dismiss if it matches
                                android.widget.Toast.makeText(context, "Ride was taken by another driver.", android.widget.Toast.LENGTH_SHORT).show()
                            }
                        }''', 
    '''DriverService.BROADCAST_RIDE_TAKEN -> {
                            val rideId = intent.getIntExtra("ride_id", -1)
                            val acceptedBy = intent.getStringExtra("accepted_by") ?: ""
                            if (ride?.id == rideId && acceptedBy != currentDriverId) {
                                onRejectRide() // Dismiss if it matches
                                android.widget.Toast.makeText(context, "Ride was taken by another driver.", android.widget.Toast.LENGTH_SHORT).show()
                            }
                        }''')

    with open(main_act_path, 'w', encoding='utf-8') as f:
        f.write(android_main)

    print("Broadcast fixes applied")
