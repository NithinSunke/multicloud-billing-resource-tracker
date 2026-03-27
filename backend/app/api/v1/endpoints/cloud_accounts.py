import oracledb

from fastapi import APIRouter, Depends, HTTPException, status

from app.api.deps import get_current_user
from app.models.user import User
from app.schemas.cloud_account import (
    CloudAccountCreateRequest,
    CloudAccountListResponse,
    CloudAccountResponse,
    CloudAccountUpdateRequest,
    CredentialRotationResponse,
)
from app.services.cloud_account_service import CloudAccountService

router = APIRouter(prefix="/cloud-accounts")


@router.post("", response_model=CloudAccountResponse, status_code=status.HTTP_201_CREATED)
async def create_cloud_account(
    payload: CloudAccountCreateRequest,
    current_user: User = Depends(get_current_user),
    cloud_account_service: CloudAccountService = Depends(CloudAccountService),
) -> CloudAccountResponse:
    try:
        return await cloud_account_service.create_account(
            user_id=current_user.user_id,
            actor_email=current_user.email,
            payload=payload,
        )
    except (ValueError, oracledb.Error) as exc:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail=str(exc))


@router.get("", response_model=CloudAccountListResponse)
async def list_cloud_accounts(
    current_user: User = Depends(get_current_user),
    cloud_account_service: CloudAccountService = Depends(CloudAccountService),
) -> CloudAccountListResponse:
    items = await cloud_account_service.list_accounts(user_id=current_user.user_id)
    return CloudAccountListResponse(items=items)


@router.put("/{cloud_account_id}", response_model=CloudAccountResponse)
async def update_cloud_account(
    cloud_account_id: int,
    payload: CloudAccountUpdateRequest,
    current_user: User = Depends(get_current_user),
    cloud_account_service: CloudAccountService = Depends(CloudAccountService),
) -> CloudAccountResponse:
    try:
        return await cloud_account_service.update_account(
            cloud_account_id=cloud_account_id,
            user_id=current_user.user_id,
            actor_email=current_user.email,
            payload=payload,
        )
    except ValueError as exc:
        status_code = status.HTTP_404_NOT_FOUND if "not found" in str(exc).lower() else status.HTTP_400_BAD_REQUEST
        raise HTTPException(status_code=status_code, detail=str(exc))
    except oracledb.Error as exc:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail=str(exc))


@router.delete("/{cloud_account_id}", status_code=status.HTTP_204_NO_CONTENT)
async def delete_cloud_account(
    cloud_account_id: int,
    current_user: User = Depends(get_current_user),
    cloud_account_service: CloudAccountService = Depends(CloudAccountService),
) -> None:
    try:
        await cloud_account_service.delete_account(
            cloud_account_id=cloud_account_id,
            user_id=current_user.user_id,
            actor_email=current_user.email,
        )
    except ValueError as exc:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail=str(exc))


@router.post("/rotate-encryption", response_model=CredentialRotationResponse)
async def rotate_cloud_account_encryption(
    current_user: User = Depends(get_current_user),
    cloud_account_service: CloudAccountService = Depends(CloudAccountService),
) -> CredentialRotationResponse:
    return await cloud_account_service.rotate_encryption_keys(
        user_id=current_user.user_id,
        actor_email=current_user.email,
    )
