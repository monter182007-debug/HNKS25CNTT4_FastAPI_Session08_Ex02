from fastapi import FastAPI, HTTPException, status, Request
from pydantic import BaseModel, Field
from typing import Optional
from enum import Enum
from datetime import date, datetime
from fastapi.responses import JSONResponse
from fastapi.exceptions import RequestValidationError

app = FastAPI(title="Asset Management API")

@app.exception_handler(HTTPException)
async def http_exception_handlers(request: Request, exc: HTTPException):
    return JSONResponse(
        status_code=exc.status_code,
        content={
            "status_code": exc.status_code,
            "error": "Bad Request" if exc.status_code == 400 else "Not Found",
            "message": exc.detail,
            "timestamp": datetime.now().isoformat(),
            "path": request.url.path
        }
    )

@app.exception_handler(RequestValidationError)
async def validation_exception_handler(request: Request, exc: RequestValidationError):
    return JSONResponse(
        status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
        content={
            "statusCode": 422,
            "error": "Validation Error",
            "message": "Dữ liệu đầu vào không hợp lệ.",
            "details": exc.errors(),
            "timestamp": datetime.now().isoformat(),
            "path": request.url.path
        }
    )

class AssetStatus(str, Enum):
    READY = "READY"
    ALLOCATED = "ALLOCATED"
    REPAIRING = "REPAIRING"
    SCRAPPED = "SCRAPPED"

class AssetCreate(BaseModel):
    serial_number: str
    model: str = Field(min_length=2, max_length=255, description="Model từ 2 đến 255 ký tự")
    stock_available: int = Field(ge=0, description="Phải lớn hơn hoặc bằng 0")
    status: AssetStatus

class AllocationCreate(BaseModel):
    asset_id: int
    employee_email: str = Field(
        pattern=r"^[a-zA-Z0-9_.+-]+@[a-zA-Z0-9-]+\.[a-zA-Z0-9-.]+$",
        description="Định dạng email hợp lệ bằng Regex"
    )
    allocated_quantity: int = Field(gt=0, description="Phải lớn hơn 0")
    start_date: date
    duration_months: int = Field(ge=1, le=12, description="Từ 1 đến 12 tháng")

assets = [
    {"id": 1, "serial_number": "SN-MAC-01", "model": "MacBook Pro M3", "stock_available": 5, "status": "READY"},
    {"id": 2, "serial_number": "SN-DELL-02", "model": "Dell UltraSharp 27", "stock_available": 10, "status": "READY"},
    {"id": 3, "serial_number": "SN-THINK-03", "model": "ThinkPad X1 Carbon", "stock_available": 0, "status": "REPAIRING"}
]

allocations = [
    {
        "id": 1,
        "asset_id": 1,
        "employee_email": "dev.nguyen@company.com",
        "allocated_quantity": 1,
        "start_date": "2026-07-01",
        "duration_months": 12
    }
]

@app.get("/assets", status_code=status.HTTP_200_OK)
def get_assets(
    keyword: Optional[str] = None,
    status_filter: Optional[str] = None,
    min_stock: Optional[int] = None
):
    result = assets

    if keyword:
        result = [asset for asset in result if keyword.strip().lower() in asset["serial_number"].strip().lower() or keyword.strip().lower() in asset["model"].strip().lower()]

    if status_filter:
        result = [asset for asset in result if status_filter == asset["status"]]

    if min_stock:
        result = [asset for asset in result if asset["stock_available"] >= min_stock]

    return result

@app.post('/assets', status_code=status.HTTP_201_CREATED)
def create_assets(payload: AssetCreate):

    is_duplicate = next((asset for asset in assets if asset["serial_number"] == payload.serial_number), None)

    if is_duplicate:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST, 
            detail="Mã serial_number đã tồn tại trong hệ thống."
        )
    
    new_asset = payload.model_dump()
    new_asset["id"] = max([asset["id"] for asset in assets], default=0) + 1

    assets.append(new_asset)
    return new_asset

@app.get("/assets/{asset_id}", status_code=status.HTTP_200_OK)
def get_assets_by_id(asset_id: int):
    target_asset = next((asset for asset in assets if asset["id"] == asset_id), None)

    if not target_asset:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Asset not found"
        )
    return target_asset

@app.put("/assets/{asset_id}", status_code=status.HTTP_200_OK)
def update_assets(asset_id: int, payload: AssetCreate):
    target_asset = next((asset for asset in assets if asset["id"] == asset_id), None)

    if not target_asset:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Asset not found"
        )
    is_duplicate = next((asset for asset in assets if asset["serial_number"] == payload.serial_number and asset["id"] != asset_id), None)

    if is_duplicate:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Mã serial_number này đã được một thiết bị khác sử dụng."
        )
        
    update_data = payload.model_dump()
    update_data["id"] = asset_id
    target_asset.update(update_data)
    
    return target_asset

@app.delete("/assets/{asset_id}", status_code=status.HTTP_204_NO_CONTENT)
def del_assets(asset_id: int):
    target_asset = next((asset for asset in assets if asset["id"] == asset_id), None)
    if not target_asset:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Asset not found"
        )
    assets.remove(target_asset)
    return

@app.post("/allocations", status_code=status.HTTP_201_CREATED)
def create_allocations(payload: AllocationCreate):
    target_asset = next((asset for asset in assets if asset["id"] == payload.asset_id), None)

    if not target_asset:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Không tìm thấy danh mục thiết bị này."
        )
    
    if target_asset["status"] != AssetStatus.READY.value:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST, 
            detail="Thiết bị trạng thái bàn giao phải có trạng thái (READY)"
        )
    
    if payload.allocated_quantity > target_asset["stock_available"]:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST, 
            detail="Số lượng thiết bị không được vượt quá số lượng tồn kho khả dụng."
        )

    new_allocation = payload.model_dump()
    new_allocation["start_date"] = new_allocation["start_date"].isoformat()
    new_allocation["id"] = max([allocation["id"] for allocation in allocations], default=0) + 1

    allocations.append(new_allocation)
    return new_allocation

@app.get("/allocations", status_code=status.HTTP_200_OK)
def get_allocations():
    return allocations