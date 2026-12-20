
"""Authentication workflows with rotating refresh tokens."""

from datetime import datetime, timezone
from uuid import uuid4, UUID

from fastapi import HTTPException
from sqlalchemy import select, update, delete
from sqlalchemy.ext.asyncio import AsyncSession

from ..models import User, RefreshToken, Consent
from ..schemas import RegisterRequest, LoginRequest, GuestRequest, RefreshRequest, TokenPair, UserOut
from ..security import hash_password, verify_password, create_access_token, create_refresh_token, decode_token, token_digest
from ..config import get_settings


def _pair(user: User, db: AsyncSession, family_id=None):
    """Generate access and refresh tokens for an authenticated user."""

    import asyncio

    # Reuse the existing token family during rotation or create a new family.
    family = family_id or uuid4()

    # Generate a refresh token and its expiration timestamp.
    token, exp = create_refresh_token(user.id, family)

    # Store only the hashed refresh token in the database for security.
    db.add(
        RefreshToken(
            user_id=user.id,
            family_id=family,
            token_hash=token_digest(token),
            expires_at=exp
        )
    )

    # Return the access and refresh tokens with the access-token lifetime.
    return TokenPair(
        access_token=create_access_token(user.id, user.role),
        refresh_token=token,
        expires_in=get_settings().access_ttl_min * 60
    )


async def register(payload: RegisterRequest, db: AsyncSession) -> UserOut:
    """
    Register a new user account.

    Used by: Registration API endpoint.
    Incoming: Registration payload and database session.
    Outgoing: Validated user response.
    """

    # Require users to accept the terms before creating an account.
    if not payload.accepted_terms:
        raise HTTPException(400, "Terms consent is required")

    # Normalize the email address to lowercase before storing or checking it.
    email = str(payload.email).lower()

    # Prevent registration if an account with the same email already exists.
    if await db.scalar(select(User).where(User.email == email)):
        raise HTTPException(409, "Email already registered")

    # Create a new user with a securely hashed password and default user role.
    user = User(
        email=email,
        password_hash=hash_password(payload.password),
        display_name=payload.display_name,
        region_code=payload.region_code,
        role="user"
    )

    # Add the user and flush to generate the database user ID.
    db.add(user)
    await db.flush()

    # Record the user's acceptance of the terms and conditions.
    db.add(
        Consent(
            user_id=user.id,
            type="terms",
            granted=True,
            version="1",
            granted_at=datetime.now(timezone.utc)
        )
    )

    # Return the newly created user using the public response schema.
    return UserOut.model_validate(user)


async def login(payload: LoginRequest, db: AsyncSession) -> TokenPair:
    """
    Authenticate an existing user and generate authentication tokens.

    Used by: Login API endpoint.
    Incoming: Login credentials and database session.
    Outgoing: Access and refresh token pair.
    """

    # Retrieve an active, non-deleted account matching the supplied email.
    user = await db.scalar(
        select(User).where(
            User.email == str(payload.email).lower(),
            User.is_active.is_(True),
            User.deleted_at.is_(None)
        )
    )

    # Reject invalid credentials or accounts without a usable password hash.
    if (
        not user
        or not user.password_hash
        or not verify_password(payload.password, user.password_hash)
    ):
        raise HTTPException(401, "Invalid credentials")

    # Record the successful login timestamp.
    user.last_login_at = datetime.now(timezone.utc)

    # Generate a new access and refresh token pair for the user.
    return _pair(user, db)


async def create_guest(payload: GuestRequest, db: AsyncSession) -> TokenPair:
    """
    Create a pseudonymous guest account.

    Used by: Guest login or anonymous onboarding API endpoint.
    Incoming: Guest request payload and database session.
    Outgoing: Access and refresh token pair.
    """

    # Require acceptance of the terms before creating a guest account.
    if not payload.accepted_terms:
        raise HTTPException(400, "Terms consent is required")

    # Create a guest user without email or password credentials.
    user = User(
        is_guest=True,
        role="user",
        region_code=payload.region_code
    )

    # Add the guest account and flush to generate its database ID.
    db.add(user)
    await db.flush()

    # Record the guest user's acceptance of the terms and conditions.
    db.add(
        Consent(
            user_id=user.id,
            type="terms",
            granted=True,
            version="1",
            granted_at=datetime.now(timezone.utc)
        )
    )

    # Generate authentication tokens for the newly created guest account.
    return _pair(user, db)


async def refresh(payload: RefreshRequest, db: AsyncSession) -> TokenPair:
    """
    Rotate a refresh token and detect token reuse.

    Used by: Token refresh API endpoint.
    Incoming: Refresh token and database session.
    Outgoing: New access and refresh token pair.
    """

    # Decode the refresh token and calculate its database lookup digest.
    data = decode_token(payload.refresh_token, "refresh")
    digest = token_digest(payload.refresh_token)

    # Find the stored refresh token and lock its row during rotation.
    row = await db.scalar(
        select(RefreshToken)
        .where(RefreshToken.token_hash == digest)
        .with_for_update()
    )

    # Reject tokens that do not exist in the database.
    if row is None:
        raise HTTPException(401, "Invalid refresh token")

    # Detect reuse of a previously revoked refresh token.
    if row.revoked_at is not None:

        # Revoke every token belonging to the same token family.
        await db.execute(
            update(RefreshToken)
            .where(RefreshToken.family_id == row.family_id)
            .values(revoked_at=datetime.now(timezone.utc))
        )

        # Persist family revocation before returning the reuse error.
        await db.commit()

        raise HTTPException(
            401,
            "Refresh token reuse detected; sign in again"
        )

    # Reject refresh tokens that have passed their expiration timestamp.
    if row.expires_at <= datetime.now(timezone.utc):
        raise HTTPException(401, "Expired refresh token")

    # Retrieve the account associated with the refresh token.
    user = await db.get(User, row.user_id)

    # Reject tokens belonging to missing or inactive accounts.
    if user is None or not user.is_active:
        raise HTTPException(401, "Inactive account")

    # Revoke the currently used refresh token to prevent further reuse.
    row.revoked_at = datetime.now(timezone.utc)

    # Generate a replacement token pair within the same token family.
    pair = _pair(user, db, row.family_id)

    # Decode the newly generated refresh token.
    new_data = decode_token(pair.refresh_token, "refresh")

    # Link the old refresh token to its replacement in the database.
    row.replaced_by = (
        await db.scalar(
            select(RefreshToken.id).where(
                RefreshToken.token_hash == token_digest(pair.refresh_token)
            )
        )
    )

    # Return the newly generated token pair.
    return pair


async def logout(user: User, refresh_token: str, db: AsyncSession) -> None:
    """
    Revoke a user's refresh token during logout.

    Used by: Logout API endpoint.
    Incoming: Authenticated user, refresh token and database session.
    Outgoing: None.
    """

    # Decode the refresh token to verify its authenticity.
    data = decode_token(refresh_token, "refresh")

    # Ensure that the supplied refresh token belongs to the authenticated user.
    if data.get("sub") != str(user.id):
        raise HTTPException(401, "Invalid refresh token")

    # Find the user's stored refresh token using its secure digest.
    row = await db.scalar(
        select(RefreshToken).where(
            RefreshToken.user_id == user.id,
            RefreshToken.token_hash == token_digest(refresh_token)
        )
    )

    # Revoke the token if it exists in the database.
    if row:
        row.revoked_at = datetime.now(timezone.utc)


async def delete_account(user: User, db: AsyncSession) -> None:
    """
    Delete a user's associated application data.

    Used by: Account deletion API endpoint.
    Incoming: Authenticated user and database session.
    Outgoing: None.
    """

    # Delete all refresh tokens associated with the user.
    await db.execute(
        delete(RefreshToken).where(RefreshToken.user_id == user.id)
    )

    # Session foreign keys cascade to encrypted messages, analyses and risk events.

    # Import the chat session model for deleting associated conversations.
    from ..models import ChatSession

    # Delete all chat sessions belonging to the user.
    await db.execute(
        delete(ChatSession).where(ChatSession.user_id == user.id)
    )

    # Remove the user's recorded consent entries.
    await db.execute(
        delete(Consent).where(Consent.user_id == user.id)
    )

    # Remove identifying account information and disable the account.
    user.email = None
    user.password_hash = None
    user.display_name = None
    user.is_active = False

    # Record the account deletion timestamp.
    user.deleted_at = datetime.now(timezone.utc)
