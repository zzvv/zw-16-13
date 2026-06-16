from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy.orm import Session
from typing import List, Optional
from datetime import datetime, timedelta
from app.core.database import get_db
from app.models.models import Inventory, SKU, WarehouseArea, StockLog
from app.schemas.schemas import InventoryOut, InventoryMove, InventoryMoveForce, StockLogOut, CapacityCheckResult
from app.routers.auth import get_current_user, require_role
from app.routers.warehouse import check_location_capacity

router = APIRouter()

def process_inventory_move(db: Session, data: InventoryMove, current_user, is_force: bool = False, force_reason: str = None):
    inv = db.query(Inventory).filter(
        Inventory.sku_id == data.sku_id,
        Inventory.location_id == data.from_location_id,
        Inventory.batch_no == data.batch_no,
        Inventory.available_qty >= data.qty,
    ).first()
    if not inv:
        raise HTTPException(status_code=400, detail="库存不足或批次不存在")
    
    if not is_force:
        check = check_location_capacity(db, data.to_location_id, data.qty)
        if check["is_over_capacity"]:
            raise HTTPException(
                status_code=400,
                detail={
                    "message": "目标库位容量不足",
                    "capacity_check": check
                }
            )

    before_src = inv.quantity
    src_force_qty = inv.force_qty or 0
    force_portion = min(data.qty, src_force_qty)
    inv.quantity -= data.qty
    inv.available_qty -= data.qty
    inv.force_qty = max(0, src_force_qty - force_portion)

    additional_force_from_this_move = 0
    if is_force:
        additional_force_from_this_move = data.qty - force_portion
    
    dest_force_increment = force_portion + additional_force_from_this_move

    dest = db.query(Inventory).filter(
        Inventory.sku_id == data.sku_id,
        Inventory.location_id == data.to_location_id,
        Inventory.batch_no == data.batch_no,
    ).first()
    if dest:
        before_dest = dest.quantity
        dest.quantity += data.qty
        dest.available_qty += data.qty
        if dest_force_increment > 0:
            dest.force_qty = (dest.force_qty or 0) + dest_force_increment
    else:
        before_dest = 0
        dest = Inventory(
            sku_id=data.sku_id,
            location_id=data.to_location_id,
            batch_no=data.batch_no,
            quantity=data.qty,
            available_qty=data.qty,
            force_qty=dest_force_increment,
            production_date=inv.production_date,
            expiry_date=inv.expiry_date,
        )
        db.add(dest)

    move_biz_type_out = "move_out_force" if is_force else "move_out"
    move_biz_type_in = "move_in_force" if is_force else "move_in"

    db.add(StockLog(
        sku_id=data.sku_id, location_id=data.from_location_id, batch_no=data.batch_no,
        change_qty=-data.qty, before_qty=before_src, after_qty=before_src - data.qty,
        biz_type=move_biz_type_out, biz_no="", operator_id=current_user.id,
        is_force=is_force,
        force_reason=force_reason if is_force else None,
    ))
    db.add(StockLog(
        sku_id=data.sku_id, location_id=data.to_location_id, batch_no=data.batch_no,
        change_qty=data.qty, before_qty=before_dest, after_qty=before_dest + data.qty,
        biz_type=move_biz_type_in, biz_no="", operator_id=current_user.id,
        is_force=is_force,
        force_reason=force_reason if is_force else None,
    ))
    db.commit()
    return {"message": "强制移库完成" if is_force else "移库完成"}

@router.get("", response_model=List[InventoryOut])
def list_inventory(
    skip: int = 0, limit: int = 100,
    sku_id: Optional[int] = None,
    location_id: Optional[int] = None,
    batch_no: Optional[str] = None,
    db: Session = Depends(get_db),
    current_user=Depends(get_current_user)
):
    q = db.query(Inventory)
    if sku_id:
        q = q.filter(Inventory.sku_id == sku_id)
    if location_id:
        q = q.filter(Inventory.location_id == location_id)
    if batch_no:
        q = q.filter(Inventory.batch_no.contains(batch_no))
    return q.offset(skip).limit(limit).all()

@router.post("/check-move-capacity", response_model=CapacityCheckResult)
def check_move_capacity(
    data: InventoryMove,
    db: Session = Depends(get_db),
    current_user=Depends(get_current_user)
):
    return check_location_capacity(db, data.to_location_id, data.qty)

@router.post("/move")
def move_inventory(
    data: InventoryMove,
    db: Session = Depends(get_db),
    current_user=Depends(get_current_user)
):
    return process_inventory_move(db, data, current_user, is_force=False)

@router.post("/move-force")
def move_inventory_force(
    data: InventoryMoveForce,
    db: Session = Depends(get_db),
    current_user=require_role("admin")
):
    return process_inventory_move(db, data.move_data, current_user, is_force=True, force_reason=data.force_reason)

@router.get("/logs", response_model=List[StockLogOut])
def get_logs(
    skip: int = 0, limit: int = 100,
    sku_id: Optional[int] = None,
    db: Session = Depends(get_db),
    current_user=Depends(get_current_user)
):
    q = db.query(StockLog).order_by(StockLog.created_at.desc())
    if sku_id:
        q = q.filter(StockLog.sku_id == sku_id)
    return q.offset(skip).limit(limit).all()

@router.get("/expiry-warning")
def expiry_warning(db: Session = Depends(get_db), current_user=Depends(get_current_user)):
    warn_date = datetime.now() + timedelta(days=7)
    return db.query(Inventory).filter(
        Inventory.expiry_date <= warn_date,
        Inventory.expiry_date >= datetime.now(),
        Inventory.quantity > 0,
    ).order_by(Inventory.expiry_date.asc()).all()

@router.get("/low-stock")
def low_stock(threshold: int = 10, db: Session = Depends(get_db), current_user=Depends(get_current_user)):
    from sqlalchemy import func
    rows = db.query(
        Inventory.sku_id,
        func.sum(Inventory.available_qty).label("total_avail")
    ).group_by(Inventory.sku_id).having(func.sum(Inventory.available_qty) < threshold).all()
    return [
        {
            "sku_id": r.sku_id,
            "sku": db.query(SKU).filter(SKU.id == r.sku_id).first(),
            "total_available": int(r.total_avail),
        }
        for r in rows
    ]
