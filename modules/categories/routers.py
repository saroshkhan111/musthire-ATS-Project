from fastapi import APIRouter, Depends, HTTPException, status
from modules.categories.schemas import CreateCategoryRequest, CategoryResponse
from modules.categories.crud import create_category ,get_all_categories,delete_category,get_all_categories_by_id,update_category
from modules.auth.dependencies import get_current_user
from modules.categories.schemas import UpdateCategoryRequest
from core.responses import ErrorMessage, AuthorizationError, ValidationError

router = APIRouter(tags=["categories"])

@router.post("/categories", response_model=dict, status_code=status.HTTP_200_OK)
async def create_category_endpoint(
    request: CreateCategoryRequest,
    current_user: dict = Depends(get_current_user)
):
    # Only HR/Admin/Manager can create categories
    if current_user['user_type'] not in ["hr", "admin", "manager"]:
        raise AuthorizationError(ErrorMessage.ROLE_NOT_ALLOWED)

    # Call CRUD
    result = create_category(request, current_user)

    # Always return 200 (even if already exists)
    if not result.success and "already exist" in result.message.lower():
        return {
            "success": True,
            "message": result.message,
            "status_code": 200,
            "data": result.data
        }

    if not result.success:
        # Any other DB error — still return 200, but success=False
        return {
            "success": False,
            "message": result.message,
            "status_code": 200,
            "data": None
        }

    # If inserted successfully
    return {
        "success": True,
        "message": result.message,
        "status_code": 200,
        "data": result.data
    }

# =====================================================================

@router.get("/categories", response_model=dict)
async def get_all_categories_endpoint():
    result = get_all_categories()

    if not result.success:
        raise ValidationError(ErrorMessage.INVALID_INPUT)

    return {
        "success": True,
        "message": "Categories retrieved successfully",
        "status_code": 200,
        "data": result.data
    }



# ==========================================================================

@router.get("/categories/{category_id}", response_model=dict)
async def get_category_by_id(category_id: str):
    result = get_all_categories_by_id(category_id)

    if not result.success:
        raise ValidationError(ErrorMessage.INVALID_INPUT)

    return {
        "success": True,
        "message": "Category retrieved successfully",
        "status_code": 200,
        "data": result.data
    }


# -------------------------------------------------------------------------------




@router.delete("/categories/{category_id}", response_model=dict)
async def delete_category_by_id(
    category_id: str,
    current_user: dict = Depends(get_current_user)
):
    if current_user['user_type'] not in ["hr", "admin", "manager"]:
        raise AuthorizationError(ErrorMessage.ROLE_NOT_ALLOWED)

    result = delete_category(category_id)

    if not result.success:
        raise ValidationError(ErrorMessage.INVALID_INPUT)

    return {
        "success": True,
        "message": result.message,
        "status_code": 200
    }




# ===========================================================================


@router.put("/categories/{category_id}", response_model=dict)
async def update_category_by_id(
    category_id: str,
    category_data: UpdateCategoryRequest,
    current_user: dict = Depends(get_current_user)
):
    if current_user['user_type'] not in ["hr", "admin", "manager"]:
        raise AuthorizationError(ErrorMessage.ROLE_NOT_ALLOWED)

    result = update_category(
        category_id=category_id,
        name=category_data.name,
        description=category_data.description,
        updated_by=current_user['user_id'],
    )

    if not result.success:
        raise ValidationError(ErrorMessage.INVALID_INPUT)

    return {
        "success": True,
        "message": result.message,
        "status_code": 200,
        "data": result.data
    }
