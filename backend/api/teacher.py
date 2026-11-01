"""
教师（学校）端接口 - 班级管理 / 学习统计 / 师生私信 / 班级资料 / 发布测试
"""
import json
import uuid

from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel
from sqlalchemy.ext.asyncio import AsyncSession

from db.database import get_db
from db import crud
from utils.security import AuthUser, get_current_user, require_teacher, resolve_student_id, resolve_teacher_id

router = APIRouter(prefix="/api/teacher", tags=["教师端"])


def _gen_join_code() -> str:
    import random
    import string
    return "".join(random.choices(string.digits + string.ascii_uppercase, k=6))


class CreateClassRequest(BaseModel):
    teacher_id: str
    name: str
    course: str = "人工智能导论"
    description: str = ""


@router.post("/classes")
async def create_class(
    req: CreateClassRequest,
    db: AsyncSession = Depends(get_db),
    current_user: AuthUser = Depends(require_teacher),
):
    """教师创建班级（生成 6 位加入码）"""
    teacher_id = resolve_teacher_id(req.teacher_id, current_user)
    if not req.name.strip():
        raise HTTPException(status_code=400, detail="班级名不能为空")
    join_code = _gen_join_code()
    record = await crud.create_class(db, req.name.strip(), teacher_id, req.course, join_code, req.description)
    return {
        "id": record.id,
        "name": record.name,
        "course": record.course,
        "join_code": record.join_code,
        "description": record.description,
        "create_time": record.create_time.strftime("%Y-%m-%d %H:%M") if record.create_time else "",
    }


@router.get("/classes")
async def list_teacher_classes(
    teacher_id: str,
    db: AsyncSession = Depends(get_db),
    current_user: AuthUser = Depends(require_teacher),
):
    """教师名下班级列表"""
    teacher_id = resolve_teacher_id(teacher_id, current_user)
    classes = await crud.get_classes_by_teacher(db, teacher_id)
    items = []
    for c in classes:
        members = await crud.get_class_members(db, c.id)
        items.append({
            "id": c.id, "name": c.name, "course": c.course, "join_code": c.join_code,
            "description": c.description,
            "member_count": sum(1 for m in members if m.status == "approved"),
            "pending_count": sum(1 for m in members if m.status == "pending"),
            "create_time": c.create_time.strftime("%Y-%m-%d %H:%M") if c.create_time else "",
        })
    return {"items": items}


class JoinClassRequest(BaseModel):
    student_id: str
    join_code: str


@router.post("/classes/join")
async def join_class(
    req: JoinClassRequest,
    db: AsyncSession = Depends(get_db),
    current_user: AuthUser = Depends(get_current_user),
):
    """学生凭班级码申请加入（生成 pending 记录）"""
    student_id = resolve_student_id(req.student_id, current_user)
    cls = await crud.get_class_by_join_code(db, (req.join_code or "").strip().upper())
    if not cls:
        raise HTTPException(status_code=404, detail="加入码无效")
    member = await crud.get_class_member(db, cls.id, student_id)
    if member:
        if member.status == "approved":
            return {"ok": True, "message": "已在班级中"}
        if member.status == "rejected":
            await crud.update_class_member_status(db, cls.id, student_id, "pending")
        return {"ok": True, "message": "已提交申请，等待教师审批"}
    await crud.add_class_member(db, cls.id, student_id, status="pending")
    return {"ok": True, "class_id": cls.id, "class_name": cls.name, "message": "申请已提交，等待教师审批"}


class ReviewMemberRequest(BaseModel):
    teacher_id: str


@router.post("/classes/{class_id}/members/{student_id}/approve")
async def approve_member(
    class_id: str, student_id: str,
    req: ReviewMemberRequest,
    db: AsyncSession = Depends(get_db),
    current_user: AuthUser = Depends(require_teacher),
):
    teacher_id = resolve_teacher_id(req.teacher_id, current_user)
    cls = await crud.get_class_by_id(db, class_id)
    if not cls or cls.teacher_id != teacher_id:
        raise HTTPException(status_code=403, detail="无权操作该班级")
    await crud.update_class_member_status(db, class_id, student_id, "approved")
    return {"ok": True, "student_id": student_id, "status": "approved"}


@router.post("/classes/{class_id}/members/{student_id}/reject")
async def reject_member(
    class_id: str, student_id: str,
    req: ReviewMemberRequest,
    db: AsyncSession = Depends(get_db),
    current_user: AuthUser = Depends(require_teacher),
):
    teacher_id = resolve_teacher_id(req.teacher_id, current_user)
    cls = await crud.get_class_by_id(db, class_id)
    if not cls or cls.teacher_id != teacher_id:
        raise HTTPException(status_code=403, detail="无权操作该班级")
    await crud.update_class_member_status(db, class_id, student_id, "rejected")
    return {"ok": True, "student_id": student_id, "status": "rejected"}


@router.post("/classes/{class_id}/members/approve_all")
async def approve_all_members(
    class_id: str,
    req: ReviewMemberRequest,
    db: AsyncSession = Depends(get_db),
    current_user: AuthUser = Depends(require_teacher),
):
    """一键通过全部待审批成员"""
    teacher_id = resolve_teacher_id(req.teacher_id, current_user)
    cls = await crud.get_class_by_id(db, class_id)
    if not cls or cls.teacher_id != teacher_id:
        raise HTTPException(status_code=403, detail="无权操作该班级")
    members = await crud.get_class_members(db, class_id)
    count = 0
    for m in members:
        if m.status == "pending":
            await crud.update_class_member_status(db, class_id, m.student_id, "approved")
            count += 1
    return {"ok": True, "approved": count}


@router.get("/classes/{class_id}/members")
async def list_members(
    class_id: str,
    db: AsyncSession = Depends(get_db),
    current_user: AuthUser = Depends(get_current_user),
):
    """成员列表（分 pending/approved）"""
    members = await crud.get_class_members(db, class_id)
    items = []
    for m in members:
        student = await crud.get_student(db, m.student_id)
        items.append({
            "student_id": m.student_id,
            "student_name": student.student_name if student else m.student_id,
            "status": m.status,
            "create_time": m.create_time.strftime("%Y-%m-%d %H:%M") if m.create_time else "",
        })
    return {"items": items}


@router.get("/my_classes")
async def my_classes(
    student_id: str,
    db: AsyncSession = Depends(get_db),
    current_user: AuthUser = Depends(get_current_user),
):
    """学生端：我加入的班级（仅 approved）"""
    student_id = resolve_student_id(student_id, current_user)
    members = await crud.get_classes_by_student(db, student_id, status="approved")
    items = []
    for m in members:
        cls = await crud.get_class_by_id(db, m.class_id)
        if not cls:
            continue
        items.append({
            "class_id": cls.id, "name": cls.name, "course": cls.course,
            "teacher_id": cls.teacher_id, "description": cls.description,
        })
    return {"items": items}


def _student_progress(db, student_id, course_kp_ids, masteries_by_student):
    """返回 (completed, total) 及进度百分数"""
    total = len(course_kp_ids)
    if total == 0:
        return 0, 0
    kp_set = set(course_kp_ids)
    ms = masteries_by_student.get(student_id, [])
    completed = sum(1 for m in ms if m.kp_id in kp_set and m.completed)
    return completed, total


@router.get("/classes/{class_id}/students")
async def class_students(
    class_id: str,
    db: AsyncSession = Depends(get_db),
    current_user: AuthUser = Depends(get_current_user),
):
    """班级每个学生的学习情况"""
    cls = await crud.get_class_by_id(db, class_id)
    if not cls:
        raise HTTPException(status_code=404, detail="班级不存在")
    course_kps = await crud.get_knowledge_points(db, course=cls.course)
    course_kp_ids = [k.kp_id for k in course_kps]
    members = [m for m in await crud.get_class_members(db, class_id) if m.status == "approved"]

    items = []
    for m in members:
        student = await crud.get_student(db, m.student_id)
        masteries = await crud.get_all_student_masteries(db, m.student_id)
        completed, total = _student_progress(db, m.student_id, course_kp_ids, {m.student_id: masteries})
        progress = round(completed / total * 100, 1) if total else 0
        records = await crud.get_answer_records(db, m.student_id, course=cls.course)
        acc = round(sum(1 for r in records if r.is_correct) / len(records) * 100, 1) if records else 0
        last_times = [x.last_learn_time for x in masteries if x.last_learn_time]
        last_active = max(last_times).strftime("%Y-%m-%d %H:%M") if last_times else "—"
        items.append({
            "student_id": m.student_id,
            "student_name": student.student_name if student else m.student_id,
            "completed": completed, "total": total, "progress": progress,
            "accuracy": acc, "last_active": last_active,
            "base_level": student.base_level if student else 3,
        })
    items.sort(key=lambda x: -x["progress"])
    return {"course": cls.course, "items": items}


@router.get("/classes/{class_id}/stats")
async def class_stats(
    class_id: str,
    db: AsyncSession = Depends(get_db),
    current_user: AuthUser = Depends(get_current_user),
):
    """班级整体统计"""
    cls = await crud.get_class_by_id(db, class_id)
    if not cls:
        raise HTTPException(status_code=404, detail="班级不存在")
    course_kps = await crud.get_knowledge_points(db, course=cls.course)
    course_kp_ids = [k.kp_id for k in course_kps]
    members = [m for m in await crud.get_class_members(db, class_id) if m.status == "approved"]

    progresses, accs = [], []
    for m in members:
        masteries = await crud.get_all_student_masteries(db, m.student_id)
        completed, total = _student_progress(db, m.student_id, course_kp_ids, {m.student_id: masteries})
        progresses.append(round(completed / total * 100, 1) if total else 0)
        records = await crud.get_answer_records(db, m.student_id, course=cls.course)
        if records:
            accs.append(round(sum(1 for r in records if r.is_correct) / len(records) * 100, 1))

    return {
        "member_count": len(members),
        "avg_progress": round(sum(progresses) / len(progresses), 1) if progresses else 0,
        "avg_accuracy": round(sum(accs) / len(accs), 1) if accs else 0,
    }


@router.get("/classes/{class_id}/students/{student_id}/detail")
async def student_detail(
    class_id: str, student_id: str,
    db: AsyncSession = Depends(get_db),
    current_user: AuthUser = Depends(get_current_user),
):
    """单生详情：6 维画像 + 各章掌握度"""
    cls = await crud.get_class_by_id(db, class_id)
    if not cls:
        raise HTTPException(status_code=404, detail="班级不存在")
    student = await crud.get_student(db, student_id)
    if not student:
        raise HTTPException(status_code=404, detail="学生不存在")
    masteries = await crud.get_all_student_masteries(db, student_id)
    return {
        "student_id": student_id,
        "student_name": student.student_name,
        "profile": {
            "base_level": student.base_level,
            "cognitive_style": student.cognitive_style,
            "learn_preference": student.learn_preference,
            "error_type": student.error_type,
            "learn_speed": student.learn_speed,
            "learn_goal": student.learn_goal,
        },
        "masteries": [
            {"kp_id": m.kp_id, "mastery": m.mastery, "completed": m.completed}
            for m in masteries
        ],
    }
