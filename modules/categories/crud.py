
from core.schemas import ServiceResult
from fastapi import HTTPException
import uuid
from dependencies.logger import Logger
from db.postgresql import execute_db_action
from core.responses import ErrorMessage
from modules.categories.models import (
    CREATE_CATEGORY_TABLE,
    UPDATE_CATEGORIES_BY_ID,
    INSERT_CATEGORY_QUERY,
    CHECK_SLUG,GET_ALL_CATEGORIES_QUERY,
    GET_ALL_CATEGORIES_QUERY_BY_ID,
    DELETE_CATAGORY_BY_ID
    )
from modules.categories.schemas import CreateCategoryRequest

logger = Logger(name="CategoryCRUD", level="INFO")



def init_tables() -> None:
    """Initialize categories table if it doesn't exist."""
    res = execute_db_action(CREATE_CATEGORY_TABLE, commit=True, ServiceResult=ServiceResult)
    if not res.success:
        raise HTTPException(status_code=500, detail=ErrorMessage.DATABASE_ERROR)
    logger.info("Categories table verified or created successfully.")


def create_category(category_data: CreateCategoryRequest, current_user: dict) -> ServiceResult:
    slug = category_data.name.lower().replace(" ", "-")

    # Step 1: Check if slug already exists
    check_result = execute_db_action(
        CHECK_SLUG, (slug,), commit=False, logger=logger, ServiceResult=ServiceResult
    )

    if check_result.success and check_result.data:
        # Slug found — return already exists
        message = f"Category '{category_data.name}' already exists."

        logger.info(message)
        return ServiceResult(
            success=False,
            message=message,
            data={"slug": slug}
        )

    # Step 2: Insert new category
    # category_id = str(uuid.uuid4())

    insert_result = execute_db_action(
        INSERT_CATEGORY_QUERY + " RETURNING id",
        (
            # category_id,
            slug,
            category_data.name,
            category_data.description,
            current_user["user_id"],
            current_user["user_id"],

        ),
        commit=True,
        fetchone=True,
        logger=logger,
        ServiceResult=ServiceResult,
    )

    if insert_result.success and insert_result.data:
        new_id = insert_result.data.get("id")
        message = f"Category '{category_data.name}' created successfully with ID {new_id}"
        logger.info(message)
        return ServiceResult(
            success=True,
            message=message,
            data={
            "id": str(new_id),
            "slug": slug,
            "name": category_data.name,
            "description": category_data.description
        }
        )

    # Step 3: Handle unexpected failure
    message = f"Already exsist '{category_data.name}'."
    logger.error(message)
    return ServiceResult(
        success=False,
        message=message)


# =====================================================================================

def get_all_categories() -> ServiceResult:
    """
    Fetch all job categories from the database.
    """
    result = execute_db_action(
        GET_ALL_CATEGORIES_QUERY,
        commit=False,
        fetchall=True,
        logger=logger,
        ServiceResult=ServiceResult,
    )

    if result.success:
        total = len(result.data) if result.data else 0
        message = f"Fetched {total} categories successfully."
        logger.info(message)
        return ServiceResult(
            success=True,
            message=message,
            data=result.data
                
            
        )

    # Log failure
    logger.error(f"Failed to fetch categories: {result.message}")
    return ServiceResult(
        success=False,
        message="Failed to fetch categories.",
        data=None
    )

# ========================================

def get_all_categories_by_id(category_id: str) -> ServiceResult:
    result = execute_db_action(
        GET_ALL_CATEGORIES_QUERY_BY_ID,
        (category_id,),
        commit=False,
        fetchone=True,
        logger=logger,
        ServiceResult=ServiceResult,
    )

    logger.info(f"Raw DB response: {result.data}")  

    if result.success and result.data:
        message = f"Fetched category '{result.data.get('name')}' successfully."
        logger.info(message)
        return ServiceResult(success=True, message=message, data=result.data)

    if result.success and not result.data:
        message = f"no data found of the {category_id}."
        logger.info(message)
        return ServiceResult(success=True, message=message, data=result.data)

    logger.error(f"Failed to fetch category: {result.message}")
    return ServiceResult(success=False, message="Database error while fetching category.", data=None)


# ============================================================================================


def update_catagory_by_id(category_id: str)-> ServiceResult:
        result = execute_db_action(
            GET_ALL_CATEGORIES_QUERY_BY_ID,
            (category_id,),
            commit=False,
            fetchone=True,
            logger=logger,
            ServiceResult=ServiceResult,
        )

        logger.info(f"Raw DB response: {result.data}")  

        if result.success and result.data:
            message = f"Fetched category '{result.data.get('name')}' successfully."
            logger.info(message)
            return ServiceResult(success=True, message=message, data=result.data)

        if result.success and not result.data:
            message = f"no data found of the {category_id}."
            logger.info(message)
            return ServiceResult(success=True, message=message, data=result.data)

        logger.error(f"Failed to fetch category: {result.message}")
        return ServiceResult(success=False, message="Database error while fetching category.", data=None)


# ==================================================


def delete_category(category_id: str) -> ServiceResult:
    result = execute_db_action(
        DELETE_CATAGORY_BY_ID,
        (category_id,),
        commit=True,
        fetchone=False,  
        logger=logger,
        ServiceResult=ServiceResult,
    )

    logger.info(f"Raw DB response: {result.data}")

    if result.success:
        message = f"Category with ID {category_id} deleted successfully."
        logger.info(message)
        return ServiceResult(
            success=True,
            message=message,
            data={"deleted_category_id": category_id}
        )

    logger.error(f"Failed to delete category: {result.message}")
    return ServiceResult(
        success=False,
        message="Database error while deleting category.",
        data=None
    )



# ==========================================================================================================

def update_category(category_id: str, name: str = None, description: str = None, updated_by: str = None) -> ServiceResult:
    result = execute_db_action(
        UPDATE_CATEGORIES_BY_ID,
        (name, name, description, updated_by, category_id),  # name used twice for slug + name
        commit=True,
        fetchone=True,
        logger=logger,
        ServiceResult=ServiceResult,
    )

    if result.success and result.data:
        message = f"Category '{result.data.get('name')}' updated successfully."
        logger.info(message)
        return ServiceResult(success=True, message=message, data=result.data)

    if result.success and not result.data:
        message = f"No category found with ID {category_id}."
        logger.warning(message)
        return ServiceResult(success=False, message=message, data=None)

    logger.error(f"Database error while updating category: {result.message}")
    return ServiceResult(success=False, message="Database error while updating category.", data=None)
