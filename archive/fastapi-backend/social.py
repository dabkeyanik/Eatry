"""
social.py — Friends, saved deals, and activity feed endpoints for Foodeals.

All routes require a valid Supabase JWT (Authorization: Bearer <token>).
The caller's UUID is extracted from the token and used as the actor for every
write operation — clients never send their own user_id in the request body.

Route prefix: /v2/social  (mounted in api.py)

Endpoints
─────────
  GET  /v2/social/me/profile          — get own profile
  PUT  /v2/social/me/profile          — update own profile (username / display_name / bio)
  GET  /v2/social/profiles/{username} — look up any profile by username

  GET  /v2/social/friends             — list accepted friends
  GET  /v2/social/friends/requests    — list pending inbound friend requests
  POST /v2/social/friends/{username}  — send a friend request
  POST /v2/social/friends/{username}/accept   — accept a pending request
  POST /v2/social/friends/{username}/decline  — decline a pending request
  DELETE /v2/social/friends/{username}        — unfriend / cancel / remove

  GET  /v2/social/me/saved-deals            — list own saved deals
  POST /v2/social/me/saved-deals/{deal_id}  — save a deal
  DELETE /v2/social/me/saved-deals/{deal_id}— unsave a deal

  GET  /v2/social/feed                — friends activity feed (last 100 events)
"""

from __future__ import annotations

import re
from contextlib import contextmanager
from typing import Optional

from fastapi import APIRouter, Depends, HTTPException, Path, Query
from pydantic import BaseModel, field_validator

import db
import auth
from logger import get_logger

log = get_logger("foodeals.social")

router = APIRouter(prefix="/v2/social", tags=["social"])

# ── helpers ───────────────────────────────────────────────────────────────────

USERNAME_RE = re.compile(r"^[a-z0-9_]{3,30}$")


@contextmanager
def _db():
    con = db.get_connection()
    try:
        yield con
    finally:
        db.release_connection(con)


def _uid(user: dict) -> str:
    """Extract the auth UUID from the decoded JWT payload."""
    uid = user.get("sub")
    if not uid:
        raise HTTPException(status_code=401, detail="Token missing sub claim")
    return uid


def _require_profile(cur, user_id: str) -> dict:
    """Fetch the caller's profile row or raise 404."""
    cur.execute("SELECT * FROM profiles WHERE user_id = %s", (user_id,))
    row = cur.fetchone()
    if not row:
        raise HTTPException(status_code=404, detail="Profile not found — complete signup first")
    return row


def _resolve_username_to_uid(cur, username: str) -> str:
    """Look up a profile by username and return its user_id or raise 404."""
    cur.execute("SELECT user_id FROM profiles WHERE username = %s", (username.lower(),))
    row = cur.fetchone()
    if not row:
        raise HTTPException(status_code=404, detail=f"User '{username}' not found")
    return str(row["user_id"])


# ── Pydantic models ───────────────────────────────────────────────────────────

_VALID_GOALS = {
    "save_money", "high_protein", "lean_gains", "big_portions", "best_value"
}


class ProfileOut(BaseModel):
    user_id: str
    username: str
    display_name: str
    avatar_url: Optional[str]
    bio: Optional[str]
    food_preferences: list[str] = []
    goal: Optional[str] = None
    share_claimed_meals: bool = True


class ProfileCreate(BaseModel):
    username: str
    display_name: str = ""
    food_preferences: list[str] = []
    goal: Optional[str] = None
    share_claimed_meals: bool = True

    @field_validator("username")
    @classmethod
    def validate_username(cls, v: str) -> str:
        v = v.lower().strip()
        if not USERNAME_RE.match(v):
            raise ValueError("username must be 3-30 chars: lowercase letters, digits, underscores")
        return v

    @field_validator("goal")
    @classmethod
    def validate_goal(cls, v: str | None) -> str | None:
        if v is not None and v not in _VALID_GOALS:
            raise ValueError(f"goal must be one of: {', '.join(sorted(_VALID_GOALS))}")
        return v


class ProfileUpdate(BaseModel):
    username: Optional[str] = None
    display_name: Optional[str] = None
    bio: Optional[str] = None
    food_preferences: Optional[list[str]] = None
    goal: Optional[str] = None
    share_claimed_meals: Optional[bool] = None

    @field_validator("username")
    @classmethod
    def validate_username(cls, v: str | None) -> str | None:
        if v is not None and not USERNAME_RE.match(v):
            raise ValueError("username must be 3-30 chars: lowercase letters, digits, underscores")
        return v

    @field_validator("goal")
    @classmethod
    def validate_goal(cls, v: str | None) -> str | None:
        if v is not None and v not in _VALID_GOALS:
            raise ValueError(f"goal must be one of: {', '.join(sorted(_VALID_GOALS))}")
        return v


class FriendshipOut(BaseModel):
    id: str
    other_user_id: str
    other_username: str
    other_display_name: str
    other_avatar_url: Optional[str]
    status: str
    created_at: str


class SavedDealOut(BaseModel):
    id: str
    deal_id: int
    deal_title: str
    brand_name: str
    brand_slug: str
    saved_at: str


class DealClaimCreate(BaseModel):
    rating: Optional[int] = None
    archive: bool = False
    shared_with_friends: Optional[bool] = None

    @field_validator("rating")
    @classmethod
    def validate_rating(cls, v: int | None) -> int | None:
        if v is not None and not (1 <= v <= 5):
            raise ValueError("rating must be between 1 and 5")
        return v


class DealClaimOut(BaseModel):
    id: str
    deal_id: int
    deal_title: str
    brand_name: str
    brand_slug: str
    rating: Optional[int]
    shared_with_friends: bool
    claimed_at: str
    archived_at: Optional[str] = None


class ArchivedDealOut(BaseModel):
    id: str
    deal_id: int
    deal_title: str
    brand_name: str
    brand_slug: str
    reason: str
    archived_at: str


class FeedEventOut(BaseModel):
    event_id: str
    actor_id: str
    actor_username: str
    actor_display_name: str
    actor_avatar_url: Optional[str]
    event_type: str
    deal_id: Optional[int]
    deal_title: Optional[str]
    brand_name: Optional[str]
    brand_slug: Optional[str]
    deal_price: Optional[float]
    protein_per_dollar: Optional[float]
    deal_rating: Optional[int]
    target_username: Optional[str]
    target_display_name: Optional[str]
    created_at: str


# ── Profile helpers ───────────────────────────────────────────────────────────

def _row_to_profile(row: dict) -> ProfileOut:
    """Convert a profiles DB row to a ProfileOut response model."""
    return ProfileOut(
        user_id=str(row["user_id"]),
        username=row["username"],
        display_name=row["display_name"],
        avatar_url=row.get("avatar_url"),
        bio=row.get("bio"),
        food_preferences=list(row.get("food_preferences") or []),
        goal=row.get("goal"),
        share_claimed_meals=bool(row.get("share_claimed_meals", True)),
    )


# ── Profile endpoints ─────────────────────────────────────────────────────────

@router.get("/me/profile", response_model=ProfileOut)
def get_own_profile(user: dict = Depends(auth.get_current_user)):
    """Return the caller's own profile."""
    uid = _uid(user)
    with _db() as con:
        with con.cursor() as cur:
            row = _require_profile(cur, uid)
    return _row_to_profile(row)


@router.post("/me/profile", response_model=ProfileOut, status_code=201)
def create_profile(
    body: ProfileCreate,
    user: dict = Depends(auth.get_current_user),
):
    """Create a profile for an existing auth user (one-time setup). Idempotent."""
    uid = _uid(user)
    with _db() as con:
        with con.cursor() as cur:
            cur.execute("SELECT * FROM profiles WHERE user_id = %s", (uid,))
            existing = cur.fetchone()
            if existing:
                return _row_to_profile(existing)
            try:
                cur.execute(
                    """
                    INSERT INTO profiles
                        (user_id, username, display_name, food_preferences, goal, share_claimed_meals)
                    VALUES (%s, %s, %s, %s, %s, %s)
                    RETURNING *
                    """,
                    (
                        uid,
                        body.username,
                        body.display_name.strip() or body.username,
                        body.food_preferences,
                        body.goal,
                        body.share_claimed_meals,
                    ),
                )
                row = cur.fetchone()
                con.commit()
            except Exception as exc:
                con.rollback()
                if "profiles_username_key" in str(exc):
                    raise HTTPException(status_code=409, detail="Username already taken")
                raise HTTPException(status_code=500, detail=f"Could not create profile: {exc}")

    return _row_to_profile(row)


@router.put("/me/profile", response_model=ProfileOut)
def update_own_profile(
    body: ProfileUpdate,
    user: dict = Depends(auth.get_current_user),
):
    """
    Upsert the caller's profile — creates the row if it doesn't exist yet
    (covers users who signed up before the auto-create trigger was added),
    then applies any provided field updates.
    """
    uid = _uid(user)
    default_username = "user_" + uid.replace("-", "")[:12]

    updates: dict = {}
    if body.username is not None:
        updates["username"] = body.username.lower()
    if body.display_name is not None:
        updates["display_name"] = body.display_name.strip()
    if body.bio is not None:
        updates["bio"] = body.bio.strip() or None
    if body.food_preferences is not None:
        updates["food_preferences"] = body.food_preferences
    if body.goal is not None:
        updates["goal"] = body.goal
    if body.share_claimed_meals is not None:
        updates["share_claimed_meals"] = body.share_claimed_meals

    with _db() as con:
        with con.cursor() as cur:
            try:
                cur.execute(
                    """
                    INSERT INTO profiles (user_id, username, display_name)
                    VALUES (%s, %s, '')
                    ON CONFLICT (user_id) DO NOTHING
                    """,
                    (uid, default_username),
                )
                if updates:
                    set_clause = ", ".join(f"{k} = %s" for k in updates)
                    values = list(updates.values()) + [uid]
                    cur.execute(
                        f"UPDATE profiles SET {set_clause} WHERE user_id = %s RETURNING *",
                        values,
                    )
                    row = cur.fetchone()
                else:
                    cur.execute("SELECT * FROM profiles WHERE user_id = %s", (uid,))
                    row = cur.fetchone()
            except Exception as exc:
                con.rollback()
                if "profiles_username_key" in str(exc):
                    raise HTTPException(status_code=409, detail="Username already taken")
                raise HTTPException(status_code=500, detail=f"Profile update failed: {exc}")
            con.commit()

    if not row:
        raise HTTPException(status_code=500, detail="Profile row missing after upsert")

    return _row_to_profile(row)


@router.get("/profiles/{username}", response_model=ProfileOut)
def get_profile_by_username(
    username: str = Path(..., min_length=3, max_length=30),
    user: dict = Depends(auth.get_current_user),
):
    """Look up any user's public profile by their username."""
    with _db() as con:
        with con.cursor() as cur:
            cur.execute(
                "SELECT * FROM profiles WHERE username = %s",
                (username.lower(),),
            )
            row = cur.fetchone()

    if not row:
        raise HTTPException(status_code=404, detail=f"User '{username}' not found")

    return _row_to_profile(row)


# ── Friends endpoints ─────────────────────────────────────────────────────────

def _friendship_to_out(row: dict, caller_uid: str) -> FriendshipOut:
    """Build FriendshipOut from a friendship join row, putting the *other* user first."""
    other_id = (
        str(row["addressee_id"])
        if str(row["requester_id"]) == caller_uid
        else str(row["requester_id"])
    )
    return FriendshipOut(
        id=str(row["id"]),
        other_user_id=other_id,
        other_username=row["other_username"],
        other_display_name=row["other_display_name"],
        other_avatar_url=row.get("other_avatar_url"),
        status=row["status"],
        created_at=row["created_at"].isoformat() if hasattr(row["created_at"], "isoformat") else str(row["created_at"]),
    )


_FRIENDSHIP_JOIN_SQL = """
    SELECT
        f.id,
        f.requester_id,
        f.addressee_id,
        f.status,
        f.created_at,
        p.username  AS other_username,
        p.display_name AS other_display_name,
        p.avatar_url   AS other_avatar_url
    FROM friendships f
    JOIN profiles p ON p.user_id = CASE
        WHEN f.requester_id = %s THEN f.addressee_id
        ELSE f.requester_id
    END
    WHERE (f.requester_id = %s OR f.addressee_id = %s)
"""


@router.get("/friends", response_model=list[FriendshipOut])
def list_friends(user: dict = Depends(auth.get_current_user)):
    """Return all accepted friends."""
    uid = _uid(user)
    with _db() as con:
        with con.cursor() as cur:
            cur.execute(
                _FRIENDSHIP_JOIN_SQL + " AND f.status = 'accepted' ORDER BY p.display_name",
                (uid, uid, uid),
            )
            rows = cur.fetchall()
    return [_friendship_to_out(r, uid) for r in rows]


@router.get("/friends/requests", response_model=list[FriendshipOut])
def list_friend_requests(user: dict = Depends(auth.get_current_user)):
    """Return pending inbound friend requests (where the caller is the addressee)."""
    uid = _uid(user)
    with _db() as con:
        with con.cursor() as cur:
            cur.execute(
                """
                SELECT
                    f.id,
                    f.requester_id,
                    f.addressee_id,
                    f.status,
                    f.created_at,
                    p.username     AS other_username,
                    p.display_name AS other_display_name,
                    p.avatar_url   AS other_avatar_url
                FROM friendships f
                JOIN profiles p ON p.user_id = f.requester_id
                WHERE f.addressee_id = %s
                  AND f.status = 'pending'
                ORDER BY f.created_at DESC
                """,
                (uid,),
            )
            rows = cur.fetchall()
    return [_friendship_to_out(r, uid) for r in rows]


@router.post("/friends/{username}", status_code=201)
def send_friend_request(
    username: str = Path(..., min_length=3, max_length=30),
    user: dict = Depends(auth.get_current_user),
):
    """Send a friend request to the user with the given username."""
    uid = _uid(user)
    with _db() as con:
        with con.cursor() as cur:
            target_uid = _resolve_username_to_uid(cur, username)
            if target_uid == uid:
                raise HTTPException(status_code=400, detail="You can't friend yourself")

            # Check for an existing row in either direction
            cur.execute(
                """
                SELECT id, status FROM friendships
                WHERE (requester_id = %s AND addressee_id = %s)
                   OR (requester_id = %s AND addressee_id = %s)
                """,
                (uid, target_uid, target_uid, uid),
            )
            existing = cur.fetchone()
            if existing:
                if existing["status"] == "accepted":
                    raise HTTPException(status_code=409, detail="Already friends")
                if existing["status"] == "pending":
                    raise HTTPException(status_code=409, detail="Friend request already sent")
                if existing["status"] == "blocked":
                    raise HTTPException(status_code=403, detail="Cannot send request")

            try:
                cur.execute(
                    "INSERT INTO friendships (requester_id, addressee_id) VALUES (%s, %s)",
                    (uid, target_uid),
                )
                con.commit()
            except Exception as exc:
                con.rollback()
                raise HTTPException(status_code=500, detail="Could not send friend request")

    return {"detail": f"Friend request sent to {username}"}


@router.post("/friends/{username}/accept")
def accept_friend_request(
    username: str = Path(..., min_length=3, max_length=30),
    user: dict = Depends(auth.get_current_user),
):
    """Accept a pending friend request from the given username."""
    uid = _uid(user)
    with _db() as con:
        with con.cursor() as cur:
            requester_uid = _resolve_username_to_uid(cur, username)

            cur.execute(
                """
                UPDATE friendships
                SET status = 'accepted'
                WHERE requester_id = %s AND addressee_id = %s AND status = 'pending'
                RETURNING id
                """,
                (requester_uid, uid),
            )
            row = cur.fetchone()
            if not row:
                raise HTTPException(
                    status_code=404,
                    detail="No pending request from that user found",
                )
            con.commit()

    return {"detail": f"Now friends with {username}"}


@router.post("/friends/{username}/decline")
def decline_friend_request(
    username: str = Path(..., min_length=3, max_length=30),
    user: dict = Depends(auth.get_current_user),
):
    """Decline a pending friend request."""
    uid = _uid(user)
    with _db() as con:
        with con.cursor() as cur:
            requester_uid = _resolve_username_to_uid(cur, username)

            cur.execute(
                """
                UPDATE friendships
                SET status = 'declined'
                WHERE requester_id = %s AND addressee_id = %s AND status = 'pending'
                RETURNING id
                """,
                (requester_uid, uid),
            )
            row = cur.fetchone()
            if not row:
                raise HTTPException(status_code=404, detail="No pending request found")
            con.commit()

    return {"detail": "Request declined"}


@router.delete("/friends/{username}")
def remove_friend(
    username: str = Path(..., min_length=3, max_length=30),
    user: dict = Depends(auth.get_current_user),
):
    """Unfriend, cancel a sent request, or remove a declined connection."""
    uid = _uid(user)
    with _db() as con:
        with con.cursor() as cur:
            target_uid = _resolve_username_to_uid(cur, username)

            cur.execute(
                """
                DELETE FROM friendships
                WHERE (requester_id = %s AND addressee_id = %s)
                   OR (requester_id = %s AND addressee_id = %s)
                RETURNING id
                """,
                (uid, target_uid, target_uid, uid),
            )
            row = cur.fetchone()
            if not row:
                raise HTTPException(status_code=404, detail="No friendship found")
            con.commit()

    return {"detail": f"Removed connection with {username}"}


# ── Saved deals endpoints ─────────────────────────────────────────────────────

@router.get("/me/saved-deals", response_model=list[SavedDealOut])
def list_saved_deals(
    limit: int = Query(50, ge=1, le=200),
    user: dict = Depends(auth.get_current_user),
):
    """Return the caller's saved deals, most recently saved first."""
    uid = _uid(user)
    with _db() as con:
        with con.cursor() as cur:
            cur.execute(
                """
                SELECT
                    sd.id,
                    sd.deal_id,
                    sd.saved_at,
                    d.title     AS deal_title,
                    b.name      AS brand_name,
                    b.slug      AS brand_slug
                FROM saved_deals sd
                JOIN deals d  ON d.id  = sd.deal_id
                JOIN brands b ON b.id  = d.brand_id
                WHERE sd.user_id = %s
                ORDER BY sd.saved_at DESC
                LIMIT %s
                """,
                (uid, limit),
            )
            rows = cur.fetchall()

    return [
        SavedDealOut(
            id=str(r["id"]),
            deal_id=r["deal_id"],
            deal_title=r["deal_title"],
            brand_name=r["brand_name"],
            brand_slug=r["brand_slug"],
            saved_at=r["saved_at"].isoformat() if hasattr(r["saved_at"], "isoformat") else str(r["saved_at"]),
        )
        for r in rows
    ]


@router.post("/me/saved-deals/{deal_id}", status_code=201)
def save_deal(
    deal_id: int = Path(..., ge=1),
    user: dict = Depends(auth.get_current_user),
):
    """Bookmark a deal. Idempotent — silently succeeds if already saved."""
    uid = _uid(user)
    with _db() as con:
        with con.cursor() as cur:
            # Verify deal exists
            cur.execute("SELECT id FROM deals WHERE id = %s", (deal_id,))
            if not cur.fetchone():
                raise HTTPException(status_code=404, detail="Deal not found")

            try:
                cur.execute(
                    "INSERT INTO saved_deals (user_id, deal_id) VALUES (%s, %s) ON CONFLICT DO NOTHING",
                    (uid, deal_id),
                )
                con.commit()
            except Exception:
                con.rollback()
                raise HTTPException(status_code=500, detail="Could not save deal")

    return {"detail": "Deal saved", "deal_id": deal_id}


@router.delete("/me/saved-deals/{deal_id}")
def unsave_deal(
    deal_id: int = Path(..., ge=1),
    user: dict = Depends(auth.get_current_user),
):
    """Remove a saved deal bookmark."""
    uid = _uid(user)
    with _db() as con:
        with con.cursor() as cur:
            cur.execute(
                "DELETE FROM saved_deals WHERE user_id = %s AND deal_id = %s RETURNING id",
                (uid, deal_id),
            )
            row = cur.fetchone()
            if not row:
                raise HTTPException(status_code=404, detail="Deal was not saved")
            con.commit()

    return {"detail": "Deal removed from saved", "deal_id": deal_id}


# ── Claimed deals endpoints ──────────────────────────────────────────────────

@router.get("/me/claimed-deals", response_model=list[DealClaimOut])
def list_claimed_deals(
    limit: int = Query(50, ge=1, le=200),
    user: dict = Depends(auth.get_current_user),
):
    """Return the caller's claimed deals, most recent first."""
    uid = _uid(user)
    with _db() as con:
        with con.cursor() as cur:
            cur.execute(
                """
                SELECT
                    cd.id,
                    cd.deal_id,
                    cd.rating,
                    cd.shared_with_friends,
                    cd.claimed_at,
                    cd.archived_at,
                    d.title AS deal_title,
                    b.name  AS brand_name,
                    b.slug  AS brand_slug
                FROM claimed_deals cd
                JOIN deals d  ON d.id = cd.deal_id
                JOIN brands b ON b.id = d.brand_id
                WHERE cd.user_id = %s
                ORDER BY cd.claimed_at DESC
                LIMIT %s
                """,
                (uid, limit),
            )
            rows = cur.fetchall()

    return [
        DealClaimOut(
            id=str(r["id"]),
            deal_id=r["deal_id"],
            deal_title=r["deal_title"],
            brand_name=r["brand_name"],
            brand_slug=r["brand_slug"],
            rating=r.get("rating"),
            shared_with_friends=bool(r["shared_with_friends"]),
            claimed_at=r["claimed_at"].isoformat() if hasattr(r["claimed_at"], "isoformat") else str(r["claimed_at"]),
            archived_at=r["archived_at"].isoformat() if r.get("archived_at") is not None and hasattr(r["archived_at"], "isoformat") else (str(r["archived_at"]) if r.get("archived_at") is not None else None),
        )
        for r in rows
    ]


@router.post("/me/claimed-deals/{deal_id}", response_model=DealClaimOut, status_code=201)
def claim_deal(
    body: DealClaimCreate,
    deal_id: int = Path(..., ge=1),
    user: dict = Depends(auth.get_current_user),
):
    """
    Record that the caller claimed / ate a deal.
    If the deal is one-time-use or the caller explicitly requested archive,
    the deal is also added to archived_deals and removed from saved_deals.
    """
    uid = _uid(user)
    with _db() as con:
        with con.cursor() as cur:
            profile = _require_profile(cur, uid)
            cur.execute(
                """
                SELECT d.id, d.title, d.one_time_use, b.name AS brand_name, b.slug AS brand_slug
                FROM deals d
                JOIN brands b ON b.id = d.brand_id
                WHERE d.id = %s
                """,
                (deal_id,),
            )
            deal = cur.fetchone()
            if not deal:
                raise HTTPException(status_code=404, detail="Deal not found")

            should_share = (
                body.shared_with_friends
                if body.shared_with_friends is not None
                else bool(profile.get("share_claimed_meals", True))
            )
            should_archive = body.archive or bool(deal.get("one_time_use"))

            try:
                if should_archive:
                    cur.execute(
                        """
                        INSERT INTO archived_deals (user_id, deal_id, reason)
                        VALUES (%s, %s, %s)
                        ON CONFLICT (user_id, deal_id) DO NOTHING
                        """,
                        (uid, deal_id, "claimed_one_time" if deal.get("one_time_use") else "claimed"),
                    )
                    cur.execute(
                        "DELETE FROM saved_deals WHERE user_id = %s AND deal_id = %s",
                        (uid, deal_id),
                    )

                if should_archive:
                    cur.execute(
                        """
                        INSERT INTO claimed_deals
                            (user_id, deal_id, rating, shared_with_friends, archived_at)
                        VALUES
                            (%s, %s, %s, %s, NOW())
                        RETURNING id, claimed_at, archived_at, rating, shared_with_friends
                        """,
                        (uid, deal_id, body.rating, should_share),
                    )
                else:
                    cur.execute(
                        """
                        INSERT INTO claimed_deals
                            (user_id, deal_id, rating, shared_with_friends, archived_at)
                        VALUES
                            (%s, %s, %s, %s, %s)
                        RETURNING id, claimed_at, archived_at, rating, shared_with_friends
                        """,
                        (uid, deal_id, body.rating, should_share, None),
                    )
                row = cur.fetchone()
                con.commit()
            except Exception as exc:
                con.rollback()
                raise HTTPException(status_code=500, detail=f"Could not claim deal: {exc}")

    return DealClaimOut(
        id=str(row["id"]),
        deal_id=deal_id,
        deal_title=deal["title"],
        brand_name=deal["brand_name"],
        brand_slug=deal["brand_slug"],
        rating=row.get("rating"),
        shared_with_friends=bool(row["shared_with_friends"]),
        claimed_at=row["claimed_at"].isoformat() if hasattr(row["claimed_at"], "isoformat") else str(row["claimed_at"]),
        archived_at=row["archived_at"].isoformat() if row.get("archived_at") is not None and hasattr(row["archived_at"], "isoformat") else (str(row["archived_at"]) if row.get("archived_at") is not None else None),
    )


# ── Archived deals endpoints ─────────────────────────────────────────────────

@router.get("/me/archived-deals", response_model=list[ArchivedDealOut])
def list_archived_deals(
    limit: int = Query(50, ge=1, le=200),
    user: dict = Depends(auth.get_current_user),
):
    """Return user-hidden deals, most recently archived first."""
    uid = _uid(user)
    with _db() as con:
        with con.cursor() as cur:
            cur.execute(
                """
                SELECT
                    ad.id,
                    ad.deal_id,
                    ad.reason,
                    ad.created_at,
                    d.title AS deal_title,
                    b.name  AS brand_name,
                    b.slug  AS brand_slug
                FROM archived_deals ad
                JOIN deals d  ON d.id = ad.deal_id
                JOIN brands b ON b.id = d.brand_id
                WHERE ad.user_id = %s
                ORDER BY ad.created_at DESC
                LIMIT %s
                """,
                (uid, limit),
            )
            rows = cur.fetchall()

    return [
        ArchivedDealOut(
            id=str(r["id"]),
            deal_id=r["deal_id"],
            deal_title=r["deal_title"],
            brand_name=r["brand_name"],
            brand_slug=r["brand_slug"],
            reason=r["reason"],
            archived_at=r["created_at"].isoformat() if hasattr(r["created_at"], "isoformat") else str(r["created_at"]),
        )
        for r in rows
    ]


@router.post("/me/archived-deals/{deal_id}", response_model=ArchivedDealOut, status_code=201)
def archive_deal(
    deal_id: int = Path(..., ge=1),
    user: dict = Depends(auth.get_current_user),
):
    """Manually hide/archive a deal for the caller."""
    uid = _uid(user)
    with _db() as con:
        with con.cursor() as cur:
            cur.execute(
                """
                SELECT d.title AS deal_title, b.name AS brand_name, b.slug AS brand_slug
                FROM deals d
                JOIN brands b ON b.id = d.brand_id
                WHERE d.id = %s
                """,
                (deal_id,),
            )
            deal = cur.fetchone()
            if not deal:
                raise HTTPException(status_code=404, detail="Deal not found")

            try:
                cur.execute(
                    """
                    INSERT INTO archived_deals (user_id, deal_id, reason)
                    VALUES (%s, %s, 'manual')
                    ON CONFLICT (user_id, deal_id)
                    DO UPDATE SET reason = EXCLUDED.reason
                    RETURNING id, created_at, reason
                    """,
                    (uid, deal_id),
                )
                row = cur.fetchone()
                con.commit()
            except Exception as exc:
                con.rollback()
                raise HTTPException(status_code=500, detail=f"Could not archive deal: {exc}")

    return ArchivedDealOut(
        id=str(row["id"]),
        deal_id=deal_id,
        deal_title=deal["deal_title"],
        brand_name=deal["brand_name"],
        brand_slug=deal["brand_slug"],
        reason=row["reason"],
        archived_at=row["created_at"].isoformat() if hasattr(row["created_at"], "isoformat") else str(row["created_at"]),
    )


@router.delete("/me/archived-deals/{deal_id}")
def unarchive_deal(
    deal_id: int = Path(..., ge=1),
    user: dict = Depends(auth.get_current_user),
):
    """Remove a deal from the caller's archived/hidden list."""
    uid = _uid(user)
    with _db() as con:
        with con.cursor() as cur:
            cur.execute(
                "DELETE FROM archived_deals WHERE user_id = %s AND deal_id = %s RETURNING id",
                (uid, deal_id),
            )
            row = cur.fetchone()
            if not row:
                raise HTTPException(status_code=404, detail="Deal was not archived")
            con.commit()

    return {"detail": "Deal restored from archive", "deal_id": deal_id}


# ── Feed endpoint ─────────────────────────────────────────────────────────────

@router.get("/feed", response_model=list[FeedEventOut])
def get_feed(
    limit: int = Query(50, ge=1, le=200),
    user: dict = Depends(auth.get_current_user),
):
    """
    Return the activity feed for the caller: their own events plus
    events from accepted friends, most recent first.

    Uses the v_friends_feed view which enforces auth.uid()-based filtering.
    We pass the caller's UID via SET LOCAL so auth.uid() resolves correctly
    outside Supabase's own connection pooler.
    """
    uid = _uid(user)
    with _db() as con:
        with con.cursor() as cur:
            # Tell Postgres who the calling user is so auth.uid() works in the view
            cur.execute("SELECT set_config('request.jwt.claims', %s, TRUE)",
                        (f'{{"sub":"{uid}"}}',))
            cur.execute(
                "SELECT * FROM v_friends_feed LIMIT %s",
                (limit,),
            )
            rows = cur.fetchall()

    def _ts(v) -> str:
        return v.isoformat() if hasattr(v, "isoformat") else str(v)

    return [
        FeedEventOut(
            event_id=str(r["event_id"]),
            actor_id=str(r["actor_id"]),
            actor_username=r["actor_username"],
            actor_display_name=r["actor_display_name"],
            actor_avatar_url=r.get("actor_avatar_url"),
            event_type=r["event_type"],
            deal_id=r.get("deal_id"),
            deal_title=r.get("deal_title"),
            brand_name=r.get("brand_name"),
            brand_slug=r.get("brand_slug"),
            deal_price=float(r["deal_price"]) if r.get("deal_price") is not None else None,
            protein_per_dollar=float(r["protein_per_dollar"]) if r.get("protein_per_dollar") is not None else None,
            deal_rating=r.get("deal_rating"),
            target_username=r.get("target_username"),
            target_display_name=r.get("target_display_name"),
            created_at=_ts(r["created_at"]),
        )
        for r in rows
    ]
