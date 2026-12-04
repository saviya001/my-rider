from sqlalchemy import Column, Integer, String, Float, Boolean, DateTime
from datetime import datetime
from database import Base

class Passenger(Base):
    __tablename__ = "passengers"

    id = Column(String, primary_key=True, index=True) # Telegram ID
    name = Column(String, index=True)
    phone = Column(String, nullable=True)
    safety_number = Column(String, nullable=True)
    language = Column(String, default="si")
    profile_pic_url = Column(String, nullable=True)
    account_status = Column(String, default="ACTIVE") # ACTIVE, SUSPENDED
    rating = Column(Float, default=5.0)
    created_at = Column(DateTime, default=datetime.utcnow)

class Driver(Base):
    __tablename__ = "drivers"
    id = Column(String, primary_key=True, index=True)
    name = Column(String)
    phone = Column(String, nullable=True, unique=True)
    password = Column(String, nullable=True) # Hashed password
    birthday = Column(String, nullable=True)
    emergency_number = Column(String, nullable=True)
    nic_number = Column(String, nullable=True)
    license_issue_date = Column(String, nullable=True)
    admin_notes = Column(String, nullable=True)
    
    vehicle_type = Column(String, nullable=True) # Bike, Tuk, Car
    vehicle_plate = Column(String, nullable=True)
    
    profile_pic_url = Column(String, nullable=True)
    driver_pic_url = Column(String, nullable=True) # driver face photo
    license_front_url = Column(String, nullable=True)
    license_back_url = Column(String, nullable=True)
    insurance_url = Column(String, nullable=True)
    vehicle_pic1_url = Column(String, nullable=True)
    vehicle_pic2_url = Column(String, nullable=True)
    book_url = Column(String, nullable=True)
    
    # Ratings & Stats
    five_stars = Column(Integer, default=0)
    four_stars = Column(Integer, default=0)
    three_stars = Column(Integer, default=0)
    two_stars = Column(Integer, default=0)
    one_star = Column(Integer, default=0)
    completed_rides = Column(Integer, default=0)
    cancelled_rides = Column(Integer, default=0)
    
    subscription_expires_at = Column(DateTime, nullable=True)
    
    license_expiry = Column(String, nullable=True)
    insurance_expiry = Column(String, nullable=True)
    
    account_status = Column(String, default="PENDING") # PENDING, APPROVED, REJECTED, SUSPENDED
    payment_due = Column(Boolean, default=False)
    
    current_lat = Column(Float, nullable=True)
    current_lon = Column(Float, nullable=True)
    is_online = Column(Boolean, default=False)

class Ride(Base):
    __tablename__ = "rides"
    id = Column(Integer, primary_key=True, index=True, autoincrement=True)
    passenger_id = Column(String, index=True)
    driver_id = Column(String, index=True, nullable=True)
    
    pickup_lat = Column(Float)
    pickup_lon = Column(Float)
    pickup_name = Column(String, default="Unknown Location")
    
    dropoff_lat = Column(Float)
    dropoff_lon = Column(Float)
    dropoff_name = Column(String, default="Unknown Location")
    
    vehicle_type = Column(String)
    status = Column(String, default="PENDING") # PENDING, ACCEPTED, ARRIVED, ON_TRIP, COMPLETED, CANCELLED
    
    dispatch_queue = Column(String, nullable=True) # JSON array of driver IDs ordered by priority
    fare = Column(Float, nullable=True)
    distance_km = Column(Float, nullable=True)
    
    # Dynamic Tracking
    actual_distance_km = Column(Float, default=0.0)
    waiting_time_minutes = Column(Float, default=0.0)
    last_lat = Column(Float, nullable=True)
    last_lon = Column(Float, nullable=True)
    cancel_reason = Column(String, nullable=True)
    cancelled_by = Column(String, nullable=True)  # "passenger" or "driver"
    
    duration_min = Column(Float, nullable=True)
    tracking_msg_id = Column(String, nullable=True)
    nearby_alert_sent = Column(Boolean, default=False)
    chat_history = Column(String, default="[]") # JSON list of messages
    rating = Column(Integer, nullable=True) # Passenger rating 1-5
    created_at = Column(DateTime, default=datetime.utcnow)

class Bid(Base):
    __tablename__ = "bids"
    id = Column(Integer, primary_key=True, index=True, autoincrement=True)
    ride_id = Column(Integer, index=True)
    driver_id = Column(String, index=True)
    amount = Column(Float)
    status = Column(String, default="PENDING") # PENDING, ACCEPTED, REJECTED
    created_at = Column(DateTime, default=datetime.utcnow)
    
class Message(Base):
    __tablename__ = "messages"
    id = Column(Integer, primary_key=True, index=True, autoincrement=True)
    ride_id = Column(Integer, index=True)
    sender = Column(String) # "passenger" or "driver"
    text = Column(String)
    created_at = Column(DateTime, default=datetime.utcnow)

class Feedback(Base):
    __tablename__ = "feedbacks"
    id = Column(Integer, primary_key=True, index=True, autoincrement=True)
    ride_id = Column(Integer, index=True)
    driver_id = Column(String, index=True)
    passenger_name = Column(String) # Admin can see
    rating = Column(Integer)
    comment = Column(String)
    created_at = Column(DateTime, default=datetime.utcnow)

class PromoCode(Base):
    __tablename__ = "promo_codes"
    id = Column(Integer, primary_key=True, index=True, autoincrement=True)
    code = Column(String, unique=True, index=True)
    discount_percentage = Column(Float)
    is_active = Column(Boolean, default=True)

class DriverNotification(Base):
    __tablename__ = "driver_notifications"
    id = Column(Integer, primary_key=True, index=True, autoincrement=True)
    driver_id = Column(String, index=True)
    title = Column(String)
    message = Column(String)
    created_at = Column(DateTime, default=datetime.utcnow)
    is_read = Column(Boolean, default=False)

class VehiclePricing(Base):
    __tablename__ = "vehicle_pricing"
    id = Column(Integer, primary_key=True, index=True, autoincrement=True)
    vehicle_type = Column(String, unique=True, index=True) # "Bike", "Tuk", "Car"
    base_fare_per_km = Column(Float)
    monthly_subscription_fee = Column(Float, default=0.0)
    waiting_charge_per_min = Column(Float, default=0.0)

class SystemSettings(Base):
    __tablename__ = "system_settings"
    id = Column(Integer, primary_key=True, index=True, autoincrement=True)
    is_surge_enabled = Column(Boolean, default=True)
    manual_surge_multiplier = Column(Float, default=1.0) # If Admin wants to force a surge (e.g. 1.5)

class AuditLog(Base):
    __tablename__ = "audit_logs"
    id = Column(Integer, primary_key=True, index=True, autoincrement=True)
    admin_user = Column(String, default="system_admin")
    action = Column(String) # e.g. "UPDATE_PRICING", "UPDATE_SURGE"
    old_value = Column(String)
    new_value = Column(String)
    timestamp = Column(DateTime, default=datetime.utcnow)

class PaymentHistory(Base):
    __tablename__ = "payment_history"
    id = Column(Integer, primary_key=True, index=True, autoincrement=True)
    driver_id = Column(String, index=True)
    amount = Column(Float)
    payment_date = Column(DateTime, default=datetime.utcnow)
    notes = Column(String, nullable=True)
    receipt_image_url = Column(String, nullable=True)
    status = Column(String, default="pending")

class SosAlert(Base):
    __tablename__ = "sos_alerts"
    id = Column(Integer, primary_key=True, index=True, autoincrement=True)
    ride_id = Column(Integer, nullable=True)
    triggered_by = Column(String, nullable=True) # "driver" or "passenger"
    driver_id = Column(String, index=True)
    driver_name = Column(String, nullable=True)
    driver_phone = Column(String, nullable=True)
    vehicle_plate = Column(String, nullable=True)
    passenger_id = Column(String, nullable=True)
    passenger_name = Column(String, nullable=True)
    passenger_phone = Column(String, nullable=True)
    lat = Column(Float, nullable=True)
    lon = Column(Float, nullable=True)
    maps_url = Column(String, nullable=True)
    is_resolved = Column(Boolean, default=False)
    created_at = Column(DateTime, default=datetime.utcnow)
