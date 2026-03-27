# Phase 3: Authentication Module

## Scope

- User registration API
- Login API
- JWT token generation and validation
- Password hashing with bcrypt
- Frontend login page and token storage

## Backend Endpoints

- `POST /api/v1/auth/register`
- `POST /api/v1/auth/login`
- `GET /api/v1/auth/me`

## Frontend Scope

- Login page at `/login`
- JWT token stored in `localStorage`
- Auth interceptor sends `Authorization: Bearer <token>`

## Validation Commands

### 1. Register User

```bash
curl -X POST http://localhost:8001/api/v1/auth/register \
  -H "Content-Type: application/json" \
  -d '{
    "email": "phase3.user@multicloud.local",
    "full_name": "Phase Three User",
    "password": "SecurePass#123"
  }'
```

Expected:

```json
{
  "message": "User registered successfully",
  "user": {
    "user_id": 2,
    "email": "phase3.user@multicloud.local",
    "full_name": "Phase Three User",
    "is_active": "Y"
  }
}
```

### 2. Login and Receive JWT

```bash
curl -X POST http://localhost:8001/api/v1/auth/login \
  -H "Content-Type: application/json" \
  -d '{
    "email": "phase3.user@multicloud.local",
    "password": "SecurePass#123"
  }'
```

Expected:

```json
{
  "access_token": "<jwt>",
  "token_type": "bearer",
  "expires_in": 3600,
  "user_email": "phase3.user@multicloud.local"
}
```

### 3. Access Protected API with Token

```bash
curl http://localhost:8001/api/v1/auth/me \
  -H "Authorization: Bearer <jwt>"
```

Expected:

```json
{
  "user_id": 2,
  "email": "phase3.user@multicloud.local",
  "full_name": "Phase Three User",
  "is_active": "Y"
}
```

### 4. Invalid Token Should Fail

```bash
curl http://localhost:8001/api/v1/auth/me \
  -H "Authorization: Bearer invalid-token"
```

Expected:

```json
{
  "detail": "Invalid or expired token"
}
```

## Expected Outcome

- Secure registration and login working
- JWT generated successfully
- Protected endpoint accepts valid JWT
- Invalid JWT is rejected with `401 Unauthorized`
