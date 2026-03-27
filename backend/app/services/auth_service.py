from datetime import timedelta
import logging
from typing import Optional

import oracledb

from app.core.config import settings
from app.core.security import create_access_token, verify_password
from app.models.user import User
from app.schemas.auth import RegistrationResponse, TokenResponse, UserResponse
from app.services.audit_service import AuditService
from app.services.user_service import UserService

logger = logging.getLogger(__name__)


class AuthService:
    def __init__(self) -> None:
        self.user_service = UserService()
        self.audit_service = AuditService()

    async def register_user(
        self,
        email: str,
        full_name: str,
        password: str,
    ) -> RegistrationResponse:
        existing_user = await self.user_service.get_user_by_email(email=email)
        if existing_user is not None:
            await self.audit_service.log_event(
                entity_name="MCT_USERS",
                entity_key=email.lower(),
                action_name="REGISTER_USER_FAILED",
                action_by=email.lower(),
                action_notes="Registration rejected because the email already exists",
            )
            raise ValueError("A user with this email already exists")

        try:
            user = await self.user_service.create_user(
                email=email,
                full_name=full_name,
                password=password,
            )
        except oracledb.Error as exc:
            error_obj = getattr(exc, "args", [None])[0]
            error_code = getattr(error_obj, "code", None)
            error_message = getattr(error_obj, "message", str(exc))

            if error_code in {1, 2291, 2292}:
                await self.audit_service.log_event(
                    entity_name="MCT_USERS",
                    entity_key=email.lower(),
                    action_name="REGISTER_USER_FAILED",
                    action_by=email.lower(),
                    action_notes="Registration failed during Oracle user creation",
                    context={"oracle_code": error_code, "oracle_message": error_message},
                )
                raise ValueError(error_message) from exc

            await self.audit_service.log_event(
                entity_name="MCT_USERS",
                entity_key=email.lower(),
                action_name="REGISTER_USER_FAILED",
                action_by=email.lower(),
                action_notes="Registration failed during Oracle user creation",
                context={"oracle_code": error_code, "oracle_message": error_message},
            )
            raise ValueError(f"Unable to register user: {error_message}") from exc

        await self.audit_service.log_event(
            entity_name="MCT_USERS",
            entity_key=str(user.user_id),
            action_name="REGISTER_USER_SUCCESS",
            action_by=user.email,
            action_notes="User registration completed successfully",
        )

        return RegistrationResponse(
            message="User registered successfully",
            user=self._to_user_response(user),
        )

    async def authenticate_user(self, email: str, password: str) -> Optional[TokenResponse]:
        try:
            user = await self.user_service.get_user_by_email(email=email)
        except Exception:
            logger.exception("User lookup failed during authentication for email=%s", email.lower())
            raise
        if user is None or user.is_active != "Y":
            await self.audit_service.log_event(
                entity_name="MCT_USERS",
                entity_key=email.lower(),
                action_name="LOGIN_FAILED",
                action_by=email.lower(),
                action_notes="Login failed because the user was not found or inactive",
            )
            return None

        if not verify_password(password, user.password_hash):
            await self.audit_service.log_event(
                entity_name="MCT_USERS",
                entity_key=str(user.user_id),
                action_name="LOGIN_FAILED",
                action_by=user.email,
                action_notes="Login failed due to invalid password",
            )
            return None

        expires_delta = timedelta(minutes=settings.jwt_expire_minutes)
        token = create_access_token(subject=user.email, expires_delta=expires_delta)
        await self.audit_service.log_event(
            entity_name="MCT_USERS",
            entity_key=str(user.user_id),
            action_name="LOGIN_SUCCESS",
            action_by=user.email,
            action_notes="JWT token issued successfully",
            context={"expires_in_seconds": settings.jwt_expire_minutes * 60},
        )
        return TokenResponse(
            access_token=token,
            expires_in=settings.jwt_expire_minutes * 60,
            user_email=user.email,
        )

    @staticmethod
    def _to_user_response(user: User) -> UserResponse:
        return UserResponse(
            user_id=user.user_id,
            email=user.email,
            full_name=user.full_name,
            is_active=user.is_active,
        )
