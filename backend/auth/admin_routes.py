"""Deprecated legacy admin router — replaced completely by isolated `backend/admin/` stack.

Kept as an empty router so existing imports never break and user cookies can NEVER access admin APIs.
"""

from fastapi import APIRouter

router = APIRouter()
