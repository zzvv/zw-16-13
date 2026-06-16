from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy.orm import Session
from sqlalchemy import func
from typing import List, Optional
from app.core.database import get_db
from app.models.models import WarehouseArea, Inventory
from app.schemas.schemas import WarehouseAreaOut, WarehouseAreaCreate, LocationCapacityOut
from app.routers.auth import get_current_user, require_role

router = APIRouter()

@router.get("/areas", response_model=List[WarehouseAreaOut])
def list_areas(zone: Optional[str] = None, db: Session = Depends(get_db), current_user=Depends(get_current_user)):
    q = db.query(WarehouseArea).filter(WarehouseArea.is_active == True)
    if zone:
        q = q.filter(WarehouseArea.zone == zone)
    return q.all()

@router.post("/areas", response_model=WarehouseAreaOut)
def create_area(data: WarehouseAreaCreate, db: Session = Depends(get_db), _: WarehouseArea = require_role("admin", "warehouse_keeper")):
    if db.query(WarehouseArea).filter(WarehouseArea.code == data.code).first():
        raise HTTPException(status_code=400, detail="库区编码已存在")
    area = WarehouseArea(**data.dict())
    db.add(area)
    db.commit()
    db.refresh(area)
    return area

@router.get("/areas/{area_id}", response_model=WarehouseAreaOut)
def get_area(area_id: int, db: Session = Depends(get_db), current_user=Depends(get_current_user)):
    area = db.query(WarehouseArea).filter(WarehouseArea.id == area_id, WarehouseArea.is_active == True).first()
    if not area:
        raise HTTPException(status_code=404, detail="库区不存在")
    return area

@router.put("/areas/{area_id}", response_model=WarehouseAreaOut)
def update_area(area_id: int, data: WarehouseAreaCreate, db: Session = Depends(get_db), _: WarehouseArea = require_role("admin", "warehouse_keeper")):
    area = db.query(WarehouseArea).filter(WarehouseArea.id == area_id).first()
    if not area:
        raise HTTPException(status_code=404, detail="库区不存在")
    for field, value in data.dict().items():
        setattr(area, field, value)
    db.commit()
    db.refresh(area)
    return area

@router.delete("/areas/{area_id}")
def delete_area(area_id: int, db: Session = Depends(get_db), _: WarehouseArea = require_role("admin")):
    area = db.query(WarehouseArea).filter(WarehouseArea.id == area_id).first()
    if not area:
        raise HTTPException(status_code=404, detail="库区不存在")
    area.is_active = False
    db.commit()
    return {"message": "库区已禁用"}

@router.get("/zones")
def get_zones():
    return [
        {"value": "receiving", "label": "收货区"},
        {"value": "storage", "label": "存储区"},
        {"value": "picking", "label": "拣货区"},
        {"value": "packing", "label": "包装区"},
        {"value": "shipping", "label": "发货区"},
        {"value": "cold", "label": "冷链区"},
        {"value": "dangerous", "label": "危险品区"},
    ]

def get_location_used_qty(db: Session, location_id: int) -> int:
    result = db.query(func.sum(Inventory.quantity)).filter(
        Inventory.location_id == location_id
    ).scalar()
    return int(result or 0)

def get_location_force_qty(db: Session, location_id: int) -> int:
    result = db.query(func.sum(Inventory.force_qty)).filter(
        Inventory.location_id == location_id
    ).scalar()
    return int(result or 0)

def check_location_capacity(db: Session, location_id: int, incoming_qty: int) -> dict:
    location = db.query(WarehouseArea).filter(
        WarehouseArea.id == location_id,
        WarehouseArea.is_active == True
    ).first()
    if not location:
        raise HTTPException(status_code=404, detail="库位不存在")
    
    current_qty = get_location_used_qty(db, location_id)
    force_qty = get_location_force_qty(db, location_id)
    after_qty = current_qty + incoming_qty
    is_over = after_qty > location.capacity
    
    return {
        "location_id": location.id,
        "location_code": location.code,
        "location_name": location.name,
        "capacity": location.capacity,
        "current_qty": current_qty,
        "force_qty": force_qty,
        "normal_qty": current_qty - force_qty,
        "incoming_qty": incoming_qty,
        "after_qty": after_qty,
        "is_over_capacity": is_over,
        "exceed_qty": max(0, after_qty - location.capacity)
    }

@router.get("/areas/{area_id}/capacity", response_model=LocationCapacityOut)
def get_area_capacity(area_id: int, db: Session = Depends(get_db), current_user=Depends(get_current_user)):
    location = db.query(WarehouseArea).filter(
        WarehouseArea.id == area_id,
        WarehouseArea.is_active == True
    ).first()
    if not location:
        raise HTTPException(status_code=404, detail="库位不存在")
    
    used_qty = get_location_used_qty(db, area_id)
    force_used_qty = get_location_force_qty(db, area_id)
    return {
        "location_id": location.id,
        "location_code": location.code,
        "location_name": location.name,
        "capacity": location.capacity,
        "used_qty": used_qty,
        "force_used_qty": force_used_qty,
        "normal_used_qty": used_qty - force_used_qty,
        "available_capacity": location.capacity - used_qty,
        "occupancy_rate": round(used_qty / location.capacity * 100, 2) if location.capacity > 0 else 0
    }

@router.post("/areas/{area_id}/check-capacity")
def check_area_capacity(
    area_id: int,
    data: dict,
    db: Session = Depends(get_db),
    current_user=Depends(get_current_user)
):
    incoming_qty = data.get("incoming_qty", 0)
    return check_location_capacity(db, area_id, incoming_qty)
