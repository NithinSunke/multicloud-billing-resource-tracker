from dataclasses import dataclass
from datetime import datetime


@dataclass
class User:
    user_id: int
    email: str
    full_name: str
    password_hash: str
    is_active: str
    created_at: datetime
