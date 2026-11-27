"""人脸认证路由（主项目新增）

接口：
- POST /api/auth/face-login   表单: username + file         人脸登录
- POST /api/auth/face-enroll  表单: files(3~5张) + username  绑定/重录人脸
- DELETE /api/auth/face-enroll query: username               解绑人脸
- GET  /api/auth/face-status/{username}                      是否已录入

依赖：httpx、python-multipart（主项目 requirements 已包含）。
前置：人脸服务已启动（FaceObject/face_service，端口 8100）。
"""
import time
from collections import defaultdict, deque
from urllib.parse import quote

import httpx
from fastapi import APIRouter, Depends, File, Form, UploadFile
from sqlalchemy.ext.asyncio import AsyncSession

from config import settings
from db import crud
from db.database import get_db
from utils.security import AuthUser, create_access_token, get_current_user

router = APIRouter(prefix="/api/auth", tags=["人脸认证"])

# 人脸服务地址（服务仅监听本机）
FACE_SERVICE_URL = "http://127.0.0.1:8100"

# 单张图片大小上限（与人脸服务 MAX_UPLOAD_MB 一致）：读取前先拒，避免大文件占内存再转发
MAX_UPLOAD_BYTES = 5 * 1024 * 1024

# 内存限流：同用户名 60 秒内最多 5 次人脸登录尝试
_RATE_WINDOW, _RATE_MAX = 60, 5
_attempts: dict[str, deque] = defaultdict(deque)


def _file_too_large(file: UploadFile) -> bool:
    try:
        return file.size is not None and file.size > MAX_UPLOAD_BYTES
    except Exception:
        return False


def _rate_limited(username: str) -> bool:
    now = time.time()
    q = _attempts[username]
    while q and now - q[0] > _RATE_WINDOW:
        q.popleft()
    if len(q) >= _RATE_MAX:
        return True
    q.append(now)
    return False


@router.post("/face-login")
async def face_login(
    username: str = Form(...),
    file: UploadFile = File(...),
    db: AsyncSession = Depends(get_db),
):
    """人脸登录：查账号 → 转发人脸服务比对 → 通过则签发与密码登录同构的 JWT（含 role）"""
    username = (username or "").strip()
    if not username or not file:
        return {"success": False, "error_code": "invalid_input", "message": "请输入用户名并采集人脸"}

    user = await crud.get_user_by_username(db, username)
    if not user:
        return {"success": False, "error_code": "not_registered", "message": "该用户尚未注册，请先注册"}

    if _rate_limited(username):
        return {"success": False, "error_code": "rate_limited", "message": "尝试过于频繁，请稍后再试"}

    if _file_too_large(file):
        return {"success": False, "error_code": "invalid_input", "message": "图片超过 5MB 上限"}

    img = await file.read()
    if not img:
        return {"success": False, "error_code": "invalid_input", "message": "人脸图片为空"}

    try:
        async with httpx.AsyncClient(timeout=30) as client:
            resp = await client.post(
                f"{FACE_SERVICE_URL}/face/verify",
                data={"username": username},
                files={"file": (file.filename or "face.jpg", img, file.content_type or "image/jpeg")},
            )
            result = resp.json()
    except (httpx.HTTPError, ValueError):
        return {"success": False, "error_code": "face_service_down", "message": "人脸服务未启动或不可达"}

    if not result.get("success"):
        return {"success": False, "error_code": result.get("error_code", "face_error"),
                "message": result.get("message", "人脸验证失败")}

    if not result.get("matched"):
        return {"success": False, "error_code": "face_mismatch",
                "message": f"人脸比对未通过（相似度 {result.get('similarity', 0.0):.3f} < 阈值 {result.get('threshold', 0.0):.2f}）"}

    return {
        "success": True,
        "username": username,
        "role": user.role,
        "student_id": user.student_id,
        "access_token": create_access_token(username, user.student_id, user.role),
        "token_type": "bearer",
        "message": "人脸登录成功",
        "similarity": result.get("similarity"),
    }


@router.post("/face-enroll")
async def face_enroll(
    files: list[UploadFile] = File(...),
    username: str = Form(default=""),
    current_user: AuthUser = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
):
    """绑定/重录人脸。

    安全规则：开启鉴权时身份一律取自 token（防替他人录脸）；
    AUTH_ENABLED=false（开发放行）时回退表单 username。
    """
    target = current_user.username.strip()
    if not target:
        if settings.AUTH_ENABLED:
            return {"success": False, "error_code": "unauthorized", "message": "请先登录后再录入人脸"}
        target = (username or "").strip()
        if not target:
            return {"success": False, "error_code": "invalid_input", "message": "无法确定要绑定的用户名"}

    user = await crud.get_user_by_username(db, target)
    if not user:
        return {"success": False, "error_code": "not_registered", "message": f"用户 {target} 尚未注册"}

    payload = []
    for i, f in enumerate(files, start=1):
        if _file_too_large(f):
            return {"success": False, "error_code": "invalid_input", "message": f"第 {i} 张图片超过 5MB 上限"}
        data = await f.read()
        payload.append(("files", (f.filename or "face.jpg", data, f.content_type or "image/jpeg")))

    try:
        async with httpx.AsyncClient(timeout=60) as client:
            resp = await client.post(
                f"{FACE_SERVICE_URL}/face/enroll",
                data={"username": target},
                files=payload,
            )
            result = resp.json()
    except (httpx.HTTPError, ValueError):
        return {"success": False, "error_code": "face_service_down", "message": "人脸服务未启动或不可达"}

    return result


@router.delete("/face-enroll")
async def face_unbind(
    current_user: AuthUser = Depends(get_current_user),
    username: str = "",
):
    """删除当前用户已录入的人脸模板（身份优先取 token，AUTH_ENABLED=false 时回退 query username）"""
    target = current_user.username.strip()
    if not target:
        if settings.AUTH_ENABLED:
            return {"success": False, "error_code": "unauthorized", "message": "请先登录后再操作"}
        target = (username or "").strip()
    if not target:
        return {"success": False, "error_code": "invalid_input", "message": "无法确定要解绑的用户名"}

    try:
        async with httpx.AsyncClient(timeout=30) as client:
            resp = await client.delete(f"{FACE_SERVICE_URL}/face/enroll/{quote(target, safe='')}")
            return resp.json()
    except (httpx.HTTPError, ValueError):
        return {"success": False, "error_code": "face_service_down", "message": "人脸服务未启动或不可达"}


@router.get("/face-status/{username}")
async def face_status(username: str):
    """查询用户是否已录入人脸（登录页提示用）"""
    try:
        async with httpx.AsyncClient(timeout=10) as client:
            resp = await client.get(f"{FACE_SERVICE_URL}/face/status/{quote(username.strip(), safe='')}")
            return resp.json()
    except (httpx.HTTPError, ValueError):
        return {"enrolled": False, "error_code": "face_service_down"}
