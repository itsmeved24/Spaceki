from fastapi import APIRouter, Depends, HTTPException, status
from pydantic import BaseModel
from supabase import Client

from app.db.supabase_client import get_supabase, get_supabase_admin
from app.auth.security import get_current_user

router = APIRouter(prefix="/auth", tags=["Authentication"])


# ── Schemas ──────────────────────────────────────────────────────────────────

class RegisterRequest(BaseModel):
    email: str
    password: str
    username: str


class LoginRequest(BaseModel):
    email: str
    password: str


class TokenResponse(BaseModel):
    access_token: str
    token_type: str = "bearer"
    user_id: str
    email: str


class UserResponse(BaseModel):
    id: str
    email: str


# ── Routes ───────────────────────────────────────────────────────────────────

@router.post("/register", response_model=TokenResponse, status_code=201,
             summary="Register a new user via Supabase Auth")
def register(
    payload: RegisterRequest,
    supabase: Client = Depends(get_supabase),
    supabase_admin: Client = Depends(get_supabase_admin),
):
    """
    Creates a new user in Supabase Auth (auth.users) with auto-confirmed email.
    Returns a Supabase JWT access token immediately by logging them in.
    """
    try:
        # 1. Create user via admin client to auto-confirm email
        user_res = supabase_admin.auth.admin.create_user({
            "email": payload.email,
            "password": payload.password,
            "email_confirm": True,
            "user_metadata": {"username": payload.username}
        })
    except Exception as e:
        err_msg = str(e)
        if "already been registered" in err_msg or "already exists" in err_msg.lower():
            raise HTTPException(status_code=400, detail="A user with this email already exists.")
        raise HTTPException(status_code=400, detail=f"Registration failed: {err_msg}")

    # 2. Sign in the user immediately to generate a session token
    try:
        login_res = supabase.auth.sign_in_with_password({
            "email": payload.email,
            "password": payload.password
        })
    except Exception as e:
        raise HTTPException(
            status_code=400,
            detail=f"User created, but automatic sign-in failed: {str(e)}"
        )

    if login_res.user is None or login_res.session is None:
        raise HTTPException(status_code=400, detail="User created, but session generation failed.")

    return TokenResponse(
        access_token=login_res.session.access_token,
        user_id=login_res.user.id,
        email=login_res.user.email,
    )


@router.post("/login", response_model=TokenResponse, summary="Login via Supabase Auth")
def login(payload: LoginRequest, supabase: Client = Depends(get_supabase)):
    """
    Authenticates with Supabase Auth and returns a JWT bearer token.
    Pass this token as `Authorization: Bearer <token>` on all protected routes.
    """
    try:
        res = supabase.auth.sign_in_with_password({
            "email": payload.email,
            "password": payload.password
        })
    except Exception as e:
        print("SIGN IN ERROR:", str(e))
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail=f"Invalid email or password: {str(e)}"
        )

    if res.user is None or res.session is None:
        raise HTTPException(status_code=401, detail="Login failed")

    return TokenResponse(
        access_token=res.session.access_token,
        user_id=res.user.id,
        email=res.user.email,
    )


@router.post("/logout", summary="Logout (invalidate Supabase session)")
def logout(
    current_user: dict = Depends(get_current_user),
    supabase: Client = Depends(get_supabase),
):
    supabase.auth.sign_out()
    return {"message": "Logged out successfully"}


@router.get("/me", response_model=UserResponse, summary="Get current user info")
def me(current_user: dict = Depends(get_current_user)):
    """Returns the currently authenticated user's id and email."""
    return UserResponse(id=current_user["id"], email=current_user["email"])
