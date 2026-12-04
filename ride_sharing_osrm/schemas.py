from typing import Literal, Optional
from pydantic import BaseModel, Field


class RideCreate(BaseModel):
    passenger_id: str = Field(..., min_length=1, max_length=64)
    pickup_lat: float = Field(..., ge=-90.0, le=90.0)
    pickup_lon: float = Field(..., ge=-180.0, le=180.0)
    pickup_name: str = Field(default="Unknown Location", max_length=255)
    dropoff_lat: float = Field(..., ge=-90.0, le=90.0)
    dropoff_lon: float = Field(..., ge=-180.0, le=180.0)
    dropoff_name: str = Field(default="Unknown Location", max_length=255)
    vehicle_type: str = Field(..., min_length=2, max_length=32)
    promo_code: Optional[str] = Field(default=None, max_length=64)


class DriverLocationUpdate(BaseModel):
    driver_id: str = Field(..., min_length=1, max_length=64)
    lat: float = Field(..., ge=-90.0, le=90.0)
    lon: float = Field(..., ge=-180.0, le=180.0)


class PassengerCreate(BaseModel):
    id: str = Field(..., min_length=1, max_length=64)
    name: str = Field(..., min_length=1, max_length=120)
    phone: Optional[str] = Field(default=None, max_length=32)
    safety_number: Optional[str] = Field(default=None, max_length=32)
    language: str = Field(default="si", max_length=8)
    profile_pic_url: Optional[str] = Field(default=None, max_length=512)


class DriverCreate(BaseModel):
    id: str = Field(..., min_length=1, max_length=64)
    name: str = Field(..., min_length=1, max_length=120)
    phone: str = Field(..., min_length=5, max_length=32)
    vehicle_plate: str = Field(..., min_length=2, max_length=32)


class RideAccept(BaseModel):
    ride_id: int = Field(..., gt=0)
    driver_id: str = Field(..., min_length=1, max_length=64)


class RideAction(BaseModel):
    ride_id: int = Field(..., gt=0)
    driver_id: str = Field(..., min_length=1, max_length=64)
    actual_distance_km: Optional[float] = Field(default=None, ge=0.0, le=2000.0)
    waiting_time_minutes: Optional[float] = Field(default=None, ge=0.0, le=1440.0)


class ToggleWaitingReq(BaseModel):
    ride_id: int = Field(..., gt=0)
    is_waiting: bool


class ChatMessage(BaseModel):
    ride_id: int = Field(..., gt=0)
    text: str = Field(..., min_length=1, max_length=2000)
    type: Optional[str] = Field(default="text", max_length=32)


class CancelRideReq(BaseModel):
    ride_id: int = Field(..., gt=0)
    reason: str = Field(default="Cancelled", max_length=500)


class BidCreate(BaseModel):
    ride_id: int = Field(..., gt=0)
    driver_id: str = Field(..., min_length=1, max_length=64)
    amount: float = Field(..., gt=0.0, le=100000.0)


class BidAction(BaseModel):
    bid_id: int = Field(..., gt=0)
    action: Literal["ACCEPT", "REJECT"]


class SosTriggerReq(BaseModel):
    ride_id: Optional[int] = Field(default=None, gt=0)
    user_id: str = Field(..., min_length=1, max_length=64)
    user_type: Literal["driver", "passenger"]
    lat: Optional[float] = Field(default=None, ge=-90.0, le=90.0)
    lon: Optional[float] = Field(default=None, ge=-180.0, le=180.0)


class RateRideReq(BaseModel):
    ride_id: int = Field(..., gt=0)
    rating: int = Field(..., ge=1, le=5)


class DriverRegisterReq(BaseModel):
    phone: str = Field(..., min_length=5, max_length=32)
    password: str = Field(..., min_length=6, max_length=128)
    name: str = Field(..., min_length=1, max_length=120)
    birthday: str = Field(..., max_length=32)
    emergency_number: str = Field(..., max_length=32)
    nic_number: str = Field(..., max_length=32)
    license_issue_date: str = Field(..., max_length=32)
    license_expiry: str = Field(..., max_length=32)
    vehicle_type: str = Field(..., min_length=2, max_length=32)
    vehicle_plate: str = Field(..., min_length=2, max_length=32)


class DriverLoginReq(BaseModel):
    phone: str = Field(..., min_length=3, max_length=32)
    password: str = Field(..., min_length=1, max_length=128)


class AdminLoginReq(BaseModel):
    password: str = Field(..., min_length=1, max_length=256)


class DriverNotifyReq(BaseModel):
    title: str = Field(default="Notification", max_length=150)
    message: str = Field(..., min_length=1, max_length=2000)


class FeedbackCreate(BaseModel):
    ride_id: int = Field(..., gt=0)
    rating: int = Field(..., ge=1, le=5)
    comment: str = Field(default="", max_length=1000)


class PromoCodeCreate(BaseModel):
    code: str = Field(..., min_length=2, max_length=32)
    discount_percentage: float = Field(..., gt=0.0, le=100.0)


class VehiclePricingUpdate(BaseModel):
    vehicle_type: str = Field(..., min_length=2, max_length=32)
    base_fare_per_km: Optional[float] = Field(default=None, gt=0.0, le=10000.0)
    monthly_subscription_fee: Optional[float] = Field(default=None, ge=0.0, le=1000000.0)
    waiting_charge_per_min: Optional[float] = Field(default=None, ge=0.0, le=10000.0)


class SystemSettingsUpdate(BaseModel):
    is_surge_enabled: bool
    manual_surge_multiplier: float = Field(..., ge=1.0, le=5.0)


class DriverCancelReq(BaseModel):
    ride_id: int = Field(..., gt=0)
    driver_id: str = Field(..., min_length=1, max_length=64)
    reason: str = Field(default="Cancelled by driver", max_length=500)
