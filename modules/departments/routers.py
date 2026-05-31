from fastapi import APIRouter, HTTPException, Depends, status
from typing import List
from modules.auth.dependencies import get_current_user
from .schemas import DepartmentCreate, DepartmentUpdate, DepartmentOut
from core.responses import ErrorMessage, AuthorizationError, NotFoundError
from . import crud

# router = APIRouter(prefix="/departments", tags=["Departments"])
router = APIRouter(tags=["Departments"])

# initialize table (safe if already exists)
try:
    crud.init_tables()
except Exception:
    pass


# ===========================================================================
@router.post("/departments", response_model=dict, status_code=status.HTTP_200_OK)
def create_department_endpoint(
    payload: DepartmentCreate,
    current_user: dict = Depends(get_current_user),
):
    # Only HR/Admin/Manager can create
    if current_user.get('user_type') not in ["hr", "admin", "manager"]:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Only HR, Admin, and Manager users can create departments.",
        )

    row = crud.create_department(payload, current_user)
    if not row:
        # defensive; crud raises 500 on DB error already
        return {"success": False, "message": "Failed to create department", "data": None}

    return {
        "success": True,
        "message": "Department created successfully",
        "status_code": 200,
        "data": row,
    }



# -----------------------------------------------------------------------------
@router.get("/departments", response_model=dict, status_code=status.HTTP_200_OK)
def list_departments_endpoint(current_user: dict = Depends(get_current_user)):
    # mirror categories style: restrict read to HR/Admin/Manager
    if current_user.get('user_type') not in ["hr", "admin", "manager"]:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Only HR, Admin, and Manager users can view departments.",
        )
    data = crud.list_departments()
    return {
        "success": True,
        "message": "Departments retrieved successfully",
        "status_code": 200,
        "data": data,
    }

# -----------------------------------------------------------------------------
@router.get("/departments/{dept_id}", response_model=dict, status_code=status.HTTP_200_OK)
def get_department_endpoint(
    dept_id: int,
    current_user: dict = Depends(get_current_user),
):
    if current_user.get('user_type') not in ["hr", "admin", "manager"]:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Only HR, Admin, and Manager users can view departments.",
        )
    row = crud.get_department(dept_id)
    if not row:
        raise NotFoundError(ErrorMessage.DEPARTMENT_NOT_FOUND)
    return {
        "success": True,
        "message": "Department retrieved successfully",
        "status_code": 200,
        "data": row,
    }

# -----------------------------------------------------------------------------
@router.put("/departments/{dept_id}", response_model=dict, status_code=status.HTTP_200_OK)
def update_department_endpoint(
    dept_id: int,
    payload: DepartmentUpdate,
    current_user: dict = Depends(get_current_user),
):
    # Only HR/Admin/Manager can update
    if current_user.get('user_type') not in ["hr", "admin", "manager"]:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Only HR, Admin, and Manager users can update departments.",
        )
    row = crud.update_department(dept_id, payload, current_user)
    if not row:
        raise NotFoundError(ErrorMessage.DEPARTMENT_NOT_FOUND)
    return {
        "success": True,
        "message": "Department updated successfully",
        "status_code": 200,
        "data": row,
    }

# -----------------------------------------------------------------------------
@router.delete("/departments/{dept_id}", response_model=dict, status_code=status.HTTP_200_OK)
def delete_department_endpoint(
    dept_id: int,
    current_user: dict = Depends(get_current_user),
):
    # Only HR/Admin/Manager can delete
    if current_user.get('user_type') not in ["hr", "admin", "manager"]:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Only HR, Admin, and Manager users can delete departments.",
        )
    if not crud.get_department(dept_id):
        raise NotFoundError(ErrorMessage.DEPARTMENT_NOT_FOUND)
    crud.delete_department(dept_id)
    return {
        "success": True,
        "message": "Department deleted successfully",
        "status_code": 200,
        "data": None,
    }
