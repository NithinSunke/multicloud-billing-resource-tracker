from typing import Any, Optional, Tuple

import oracledb

from app.core.security import get_password_hash
from app.db.oracle import oracle_pool
from app.models.user import User


class UserService:
    async def get_user_by_email(self, email: str) -> Optional[User]:
        async with oracle_pool.connection() as connection:
            async with connection.cursor() as cursor:
                result_cursor = cursor.var(oracledb.CURSOR)
                await cursor.execute(
                    """
                    BEGIN
                        :result := mct_auth_pkg.get_user_by_email(:email);
                    END;
                    """,
                    {"result": result_cursor, "email": email},
                )
                ref_cursor = result_cursor.getvalue()
                row: Optional[Tuple[Any, ...]] = await ref_cursor.fetchone()

        if row is None:
            return None

        return User(
            user_id=row[0],
            email=row[1],
            full_name=row[2],
            password_hash=row[3],
            is_active=row[4],
            created_at=row[5],
        )

    async def create_user(self, email: str, full_name: str, password: str) -> User:
        password_hash = get_password_hash(password)

        async with oracle_pool.connection() as connection:
            async with connection.cursor() as cursor:
                await cursor.execute(
                    """
                    BEGIN
                        mct_auth_pkg.create_user(
                            p_email         => :email,
                            p_full_name     => :full_name,
                            p_password_hash => :password_hash,
                            p_created_by    => :created_by
                        );
                    END;
                    """,
                    {
                        "email": email,
                        "full_name": full_name,
                        "password_hash": password_hash,
                        "created_by": email,
                    },
                )
                await connection.commit()

        created_user = await self.get_user_by_email(email)
        if created_user is None:
            raise ValueError("User creation failed")
        return created_user
