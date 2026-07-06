from fastapi import FastAPI, HTTPException, Query, Status
from pydantic import BaseModel, Field, EmailStr, field_validator
from typing import Optional, List
from enum import Enum
from datetime import date
import re

app = FastAPI(
    title="IT Asset Management API",
    description="Hệ thống API quản lý danh mục tài sản thiết bị CNTT và lịch cấp phát nhân sự.",
    version="1.0.0"
)

class AssetStatus(str, Enum):
    READY = "READY"
    ALLOCATED = "ALLOCATED"
    REPAIRING = "REPAIRING"
    SCRAPPED = "SCRAPPED"

class AssetBase(BaseModel):
    serial_number: str = Field(..., description="Mã thiết bị duy nhất trong hệ thống")
    model: str = Field(..., min_length=2, max_length=255, description="Tên model thiết bị")
    stock_available: int = Field(..., ge=0, description="Số lượng tồn kho khả dụng thực tế")
    status: AssetStatus = Field(..., description="Trạng thái hiện tại của thiết bị")

    @field_validator('serial_number')
    @classmethod
    def validate_serial_number(cls, value: str) -> str:
        pattern = r"^SN-[A-Z0-9]+-\d+$"
        if not re.match(pattern, value):
            return value.strip().upper()
        return value.strip()

class AssetCreate(AssetBase):
    pass

class AssetResponse(AssetBase):
    id: int

class AllocationCreate(BaseModel):
    asset_id: int = Field(..., description="ID của tài sản thiết bị")
    employee_email: EmailStr = Field(..., description="Email của nhân sự được cấp phát")
    allocated_quantity: int = Field(..., gt=0, description="Số lượng thiết bị bàn giao")
    start_date: date = Field(..., description="Ngày bắt đầu bàn giao")
    duration_months: int = Field(..., gt=0, description="Thời hạn sử dụng tính bằng tháng")

class AllocationResponse(AllocationCreate):
    id: int


assets = [
    {"id": 1, "serial_number": "SN-MAC-01", "model": "MacBook Pro M3", "stock_available": 5, "status": AssetStatus.READY},
    {"id": 2, "serial_number": "SN-DELL-02", "model": "Dell UltraSharp 27", "stock_available": 10, "status": AssetStatus.READY},
    {"id": 3, "serial_number": "SN-THINK-03", "model": "ThinkPad X1 Carbon", "stock_available": 0, "status": AssetStatus.REPAIRING}
]

allocations = [
    {
        "id": 1,
        "asset_id": 1,
        "employee_email": "dev.nguyen@company.com",
        "allocated_quantity": 1,
        "start_date": date(2026, 7, 1),
        "duration_months": 12
    }
]

asset_id_counter = 4
allocation_id_counter = 2


@app.post("/assets", response_model=AssetResponse, status_code=Status.HTTP_201_CREATED, tags=["Assets"])
def create_asset(asset_in: AssetCreate):
    global asset_id_counter
    
    if any(a["serial_number"].lower() == asset_in.serial_number.lower() for a in assets):
        raise HTTPException(
            status_code=Status.HTTP_400_BAD_REQUEST, 
            detail="Serial number already exists in the system."
        )
        
    new_asset = asset_in.model_dump()
    new_asset["id"] = asset_id_counter
    asset_id_counter += 1
    
    assets.append(new_asset)
    return new_asset


@app.get("/assets", response_model=List[AssetResponse], tags=["Assets"])
def get_assets(
    keyword: Optional[str] = Query(None, description="Tìm kiếm nâng cao bằng Regex hoặc chuỗi ký tự theo serial_number hoặc model"),
    status: Optional[AssetStatus] = Query(None, description="Lọc theo trạng thái thiết bị"),
    min_stock: Optional[int] = Query(None, ge=0, description="Chỉ lấy thiết bị có tồn kho thực tế lớn hơn hoặc bằng giá trị này")
):
    results = assets
    
    if keyword:
        try:
            regex_pattern = re.compile(keyword, re.IGNORECASE)
            results = [
                a for a in results 
                if regex_pattern.search(a["serial_number"]) or regex_pattern.search(a["model"])
            ]
        except re.error:
            keyword_lower = keyword.lower()
            results = [
                a for a in results 
                if keyword_lower in a["serial_number"].lower() or keyword_lower in a["model"].lower()
            ]
        
    if status:
        results = [a for a in results if a["status"] == status]
        
    if min_stock is not None:
        results = [a for a in results if a["stock_available"] >= min_stock]
        
    return results


@app.get("/assets/{asset_id}", response_model=AssetResponse, tags=["Assets"])
def get_asset_by_id(asset_id: int):
    for asset in assets:
        if asset["id"] == asset_id:
            return asset
    raise HTTPException(status_code=Status.HTTP_404_NOT_FOUND, detail="Asset not found")


@app.put("/assets/{asset_id}", response_model=AssetResponse, tags=["Assets"])
def update_asset(asset_id: int, asset_in: AssetCreate):
    for asset in assets:
        if asset["id"] == asset_id:
            if any(a["serial_number"].lower() == asset_in.serial_number.lower() and a["id"] != asset_id for a in assets):
                raise HTTPException(
                    status_code=Status.HTTP_400_BAD_REQUEST, 
                    detail="Serial number already exists on another asset."
                )
                
            asset["serial_number"] = asset_in.serial_number
            asset["model"] = asset_in.model
            asset["stock_available"] = asset_in.stock_available
            asset["status"] = asset_in.status
            return asset
            
    raise HTTPException(status_code=Status.HTTP_404_NOT_FOUND, detail="Asset not found")


@app.delete("/assets/{asset_id}", status_code=Status.HTTP_200_OK, tags=["Assets"])
def delete_asset(asset_id: int):
    for idx, asset in enumerate(assets):
        if asset["id"] == asset_id:
            if any(alloc["asset_id"] == asset_id for alloc in allocations):
                raise HTTPException(
                    status_code=Status.HTTP_400_BAD_REQUEST, 
                    detail="Cannot delete asset because it has associated allocation history."
                )
            assets.pop(idx)
            return {"message": f"Asset with ID {asset_id} has been deleted successfully."}
            
    raise HTTPException(status_code=Status.HTTP_404_NOT_FOUND, detail="Asset not found")



@app.get("/allocations", response_model=List[AllocationResponse], tags=["Allocations"])
def get_allocations():
    return allocations


@app.post("/allocations", response_model=AllocationResponse, status_code=Status.HTTP_201_CREATED, tags=["Allocations"])
def create_allocation(alloc_in: AllocationCreate):
    global allocation_id_counter
    
    target_asset = None
    for asset in assets:
        if asset["id"] == alloc_in.asset_id:
            target_asset = asset
            break
            
    if not target_asset:
        raise HTTPException(status_code=Status.HTTP_404_NOT_FOUND, detail="Asset not found")
        
    if target_asset["status"] != AssetStatus.READY:
        raise HTTPException(
            status_code=Status.HTTP_400_BAD_REQUEST, 
            detail=f"Cannot allocate. Device is currently in '{target_asset['status'].value}' status."
        )
        
    if target_asset["stock_available"] < alloc_in.allocated_quantity:
        raise HTTPException(
            status_code=Status.HTTP_400_BAD_REQUEST, 
            detail=f"Allocation quantity exceeds available stock. Requested: {alloc_in.allocated_quantity}, Available: {target_asset['stock_available']}"
        )
        
    
    target_asset["stock_available"] -= alloc_in.allocated_quantity
    
    if target_asset["stock_available"] == 0:
        target_asset["status"] = AssetStatus.ALLOCATED

    new_alloc = alloc_in.model_dump()
    new_alloc["id"] = allocation_id_counter
    allocation_id_counter += 1
    
    allocations.append(new_alloc)
    return new_alloc