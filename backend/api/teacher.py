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
import aiofiles
from pathlib import Path
from fastapi import File, Form, UploadFile
from fastapi.responses import FileResponse
from utils import files
from api.exercise import _judge, _format_answer, _serialize_question, _chapter_bank, _chapter_names, _is_sc
from agents.question_gen_agent import generate_questions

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


class SendMessageRequest(BaseModel):
    sender_id: str
    receiver_id: str
    content: str
    class_id: str = None


@router.post("/messages")
async def send_message(
    req: SendMessageRequest,
    db: AsyncSession = Depends(get_db),
    current_user: AuthUser = Depends(get_current_user),
):
    """发送私信；开启鉴权时以 token 身份为准（防伪造 sender）"""
    sender_id = current_user.student_id or req.sender_id
    if not (req.content or "").strip():
        raise HTTPException(status_code=400, detail="消息不能为空")
    record = await crud.add_message(db, sender_id, req.receiver_id, req.content.strip(), req.class_id)
    return {
        "id": record.id, "sender_id": record.sender_id, "receiver_id": record.receiver_id,
        "content": record.content, "is_read": record.is_read,
        "create_time": record.create_time.strftime("%Y-%m-%d %H:%M:%S") if record.create_time else "",
    }


@router.get("/messages/conversations")
async def list_conversations(
    my_id: str,
    db: AsyncSession = Depends(get_db),
    current_user: AuthUser = Depends(get_current_user),
):
    """教师统一收件箱：按发送者聚合，含未读数"""
    my_id = current_user.student_id or my_id
    received = await crud.get_messages_received(db, my_id)
    conv = {}
    for m in received:
        c = conv.setdefault(m.sender_id, {"peer_id": m.sender_id, "unread": 0, "last": m})
        c["last"] = m
        if not m.is_read:
            c["unread"] += 1
    items = []
    for peer_id, c in conv.items():
        peer = await crud.get_student(db, peer_id)
        items.append({
            "peer_id": peer_id,
            "peer_name": peer.student_name if peer else peer_id,
            "unread": c["unread"],
            "last_content": c["last"].content,
            "last_time": c["last"].create_time.strftime("%Y-%m-%d %H:%M") if c["last"].create_time else "",
        })
    items.sort(key=lambda x: x["last_time"], reverse=True)
    return {"items": items}


@router.get("/messages/{peer_id}")
async def get_messages(
    peer_id: str,
    my_id: str,
    db: AsyncSession = Depends(get_db),
    current_user: AuthUser = Depends(get_current_user),
):
    """当前用户与 peer 的消息记录（时间正序）"""
    my_id = current_user.student_id or my_id
    msgs = await crud.get_messages_between(db, my_id, peer_id)
    return {"items": [
        {
            "id": m.id, "sender_id": m.sender_id, "receiver_id": m.receiver_id,
            "content": m.content, "is_read": m.is_read,
            "create_time": m.create_time.strftime("%Y-%m-%d %H:%M:%S") if m.create_time else "",
        }
        for m in msgs
    ]}


class ReadRequest(BaseModel):
    reader_id: str
    peer_id: str


@router.post("/messages/read")
async def mark_read(
    req: ReadRequest,
    db: AsyncSession = Depends(get_db),
    current_user: AuthUser = Depends(get_current_user),
):
    """把 peer→reader 的消息标记为已读"""
    reader_id = current_user.student_id or req.reader_id
    await crud.mark_messages_read(db, req.peer_id, reader_id)
    return {"ok": True}


def _serialize_material(m) -> dict:
    return {
        "id": m.id, "class_id": m.class_id, "title": m.title,
        "file_size": m.file_size, "file_type": m.file_type, "kp_id": m.kp_id,
        "create_time": m.create_time.strftime("%Y-%m-%d %H:%M") if m.create_time else "",
    }


@router.post("/materials")
async def upload_material(
    class_id: str = Form(...),
    teacher_id: str = Form(...),
    kp_id: str = Form(None),
    file: UploadFile = File(...),
    db: AsyncSession = Depends(get_db),
    current_user: AuthUser = Depends(require_teacher),
):
    """教师上传班级资料（仅文件，复用 utils/files.py 校验）"""
    teacher_id = resolve_teacher_id(teacher_id, current_user)
    cls = await crud.get_class_by_id(db, class_id)
    if not cls or cls.teacher_id != teacher_id:
        raise HTTPException(status_code=403, detail="无权操作该班级")
    title = Path(file.filename or "资料").name.strip() or "资料"
    ext = Path(title).suffix.lstrip(".").lower()
    if not ext or ext not in files.ALLOWED_EXTENSIONS:
        raise HTTPException(status_code=400, detail=f"不支持的文件类型：{ext or '未知'}")

    files.ensure_upload_dir()
    stored_name = f"{uuid.uuid4().hex}.{ext}"
    dest = files.textbook_path(stored_name)
    size = 0
    try:
        async with aiofiles.open(dest, "wb") as out:
            while True:
                chunk = await file.read(1024 * 1024)
                if not chunk:
                    break
                size += len(chunk)
                if size > files.MAX_UPLOAD_BYTES:
                    raise HTTPException(status_code=413, detail="文件过大（上限 50MB）")
                await out.write(chunk)
    except Exception:
        files.delete_textbook_file(stored_name)
        raise

    record = await crud.create_material(db, class_id, teacher_id, title, stored_name, size, ext, kp_id)
    return _serialize_material(record)


@router.get("/classes/{class_id}/materials")
async def list_materials(
    class_id: str,
    db: AsyncSession = Depends(get_db),
    current_user: AuthUser = Depends(get_current_user),
):
    """班级资料列表（教师与学生均可见）"""
    materials = await crud.get_materials_by_class(db, class_id)
    return {"items": [_serialize_material(m) for m in materials]}


@router.get("/materials/{material_id}/download")
async def download_material(
    material_id: str,
    db: AsyncSession = Depends(get_db),
    current_user: AuthUser = Depends(get_current_user),
):
    """下载 / 预览班级资料文件"""
    m = await crud.get_material(db, material_id)
    if not m:
        raise HTTPException(status_code=404, detail="资料不存在")
    path = files.textbook_path(m.stored_name)
    if not path.exists():
        raise HTTPException(status_code=404, detail="文件已丢失")
    return FileResponse(path, filename=m.title, content_disposition_type="inline")


@router.delete("/materials/{material_id}")
async def delete_material_endpoint(
    material_id: str,
    teacher_id: str,
    db: AsyncSession = Depends(get_db),
    current_user: AuthUser = Depends(require_teacher),
):
    """教师删除班级资料（同时删除磁盘文件）"""
    teacher_id = resolve_teacher_id(teacher_id, current_user)
    m = await crud.get_material(db, material_id)
    if not m:
        raise HTTPException(status_code=404, detail="资料不存在")
    cls = await crud.get_class_by_id(db, m.class_id)
    if not cls or cls.teacher_id != teacher_id:
        raise HTTPException(status_code=403, detail="无权操作该班级")
    files.delete_textbook_file(m.stored_name)
    await crud.delete_material(db, material_id)
    return {"ok": True}


class GenerateRequest(BaseModel):
    teacher_id: str
    chapter_id: str
    difficulty: int = 3
    source: str = "agent"   # agent | bank


@router.post("/tests/generate")
async def generate_test_questions(
    req: GenerateRequest,
    db: AsyncSession = Depends(get_db),
    current_user: AuthUser = Depends(require_teacher),
):
    """一键出题：source=agent 用 Agent 生成；source=bank 直接取章节题库。返回含答案的完整题目（教师预览用）"""
    chapter_name = _chapter_names(req.chapter_id).get(req.chapter_id, req.chapter_id)
    course = "软件安全技术" if _is_sc(req.chapter_id) else "人工智能导论"

    if req.source == "bank":
        bank = [q for q in _chapter_bank(req.chapter_id) if q["chapter_id"] == req.chapter_id]
        return {"course": course, "source": "bank", "questions": [dict(q) for q in bank]}

    kps = await crud.get_kps_by_chapter(db, req.chapter_id)
    kp_list = [{"kp_id": k.kp_id, "name": k.name} for k in kps]
    items = await generate_questions(chapter_name, kp_list, req.difficulty, course)
    if not items:
        bank = [q for q in _chapter_bank(req.chapter_id) if q["chapter_id"] == req.chapter_id]
        return {"course": course, "source": "bank", "questions": [dict(q) for q in bank]}
    for it in items:
        it["ex_id"] = f"tg_{uuid.uuid4().hex[:8]}"
        it["chapter_id"] = req.chapter_id
    return {"course": course, "source": "agent", "questions": items}


class CreateTestRequest(BaseModel):
    teacher_id: str
    class_id: str
    title: str
    course: str = "人工智能导论"
    chapter_id: str = None
    questions: list = []
    deadline: str = None


@router.post("/tests")
async def create_test(
    req: CreateTestRequest,
    db: AsyncSession = Depends(get_db),
    current_user: AuthUser = Depends(require_teacher),
):
    """保存/发布测试：questions 为完整题目 JSON（三来源统一结构）"""
    teacher_id = resolve_teacher_id(req.teacher_id, current_user)
    cls = await crud.get_class_by_id(db, req.class_id)
    if not cls or cls.teacher_id != teacher_id:
        raise HTTPException(status_code=403, detail="无权操作该班级")
    if not req.title.strip() or not req.questions:
        raise HTTPException(status_code=400, detail="标题与题目不能为空")
    from datetime import datetime
    deadline = None
    if req.deadline:
        try:
            deadline = datetime.fromisoformat(req.deadline)
        except ValueError:
            deadline = None
    record = await crud.create_teacher_test(
        db, teacher_id, req.class_id, req.title.strip(), req.course,
        json.dumps(req.questions, ensure_ascii=False), req.chapter_id, deadline,
    )
    return {"id": record.id, "title": record.title, "course": record.course}


@router.get("/classes/{class_id}/tests")
async def list_class_tests(
    class_id: str,
    db: AsyncSession = Depends(get_db),
    current_user: AuthUser = Depends(get_current_user),
):
    """班级测试列表（不含题目正文）"""
    tests = await crud.get_tests_by_class(db, class_id)
    return {"items": [
        {
            "id": t.id, "title": t.title, "course": t.course,
            "create_time": t.create_time.strftime("%Y-%m-%d %H:%M") if t.create_time else "",
            "deadline": t.deadline.strftime("%Y-%m-%d %H:%M") if t.deadline else "",
        }
        for t in tests
    ]}


@router.get("/tests/{test_id}")
async def get_test(
    test_id: str,
    db: AsyncSession = Depends(get_db),
    current_user: AuthUser = Depends(get_current_user),
):
    """测试详情 + 题目（不含答案，供学生作答）"""
    test = await crud.get_teacher_test(db, test_id)
    if not test:
        raise HTTPException(status_code=404, detail="测试不存在")
    questions = json.loads(test.questions) if test.questions else []
    return {
        "id": test.id, "title": test.title, "course": test.course,
        "deadline": test.deadline.strftime("%Y-%m-%d %H:%M") if test.deadline else "",
        "questions": [_serialize_question(q) for q in questions],
    }


class SubmitTestRequest(BaseModel):
    student_id: str
    answers: list = []   # [{"ex_id": str, "student_answer": Any}]


@router.post("/tests/{test_id}/submit")
async def submit_test(
    test_id: str,
    req: SubmitTestRequest,
    db: AsyncSession = Depends(get_db),
    current_user: AuthUser = Depends(get_current_user),
):
    """学生提交测试：服务端判分（编程题不判分），写 TestSubmission"""
    student_id = resolve_student_id(req.student_id, current_user)
    test = await crud.get_teacher_test(db, test_id)
    if not test:
        raise HTTPException(status_code=404, detail="测试不存在")

    questions = json.loads(test.questions) if test.questions else []
    answer_map = {a.get("ex_id"): a.get("student_answer") for a in req.answers}
    judged = [q for q in questions if q["type"] != "编程题"]

    def _has_answer(v) -> bool:
        return v is not None and v != "" and v != []

    missing = [q["ex_id"] for q in judged if not _has_answer(answer_map.get(q["ex_id"]))]
    if missing:
        raise HTTPException(status_code=400, detail="还有题目未作答，请完成全部判分题目后再提交")

    correct = 0
    wrong = 0
    detail = []
    for q in judged:
        is_correct = _judge(q, answer_map.get(q["ex_id"]))
        if is_correct:
            correct += 1
        else:
            wrong += 1
        detail.append({
            "ex_id": q["ex_id"], "type": q["type"], "is_correct": is_correct,
            "student_answer": _format_answer(q, answer_map.get(q["ex_id"])),
            "correct_answer": _format_answer(q, q["answer"]),
            "analysis": q.get("analysis", ""),
        })

    total = len(judged)
    accuracy = round(correct / total * 100, 1) if total else 0.0
    await crud.upsert_test_submission(
        db, test_id, student_id, json.dumps(req.answers, ensure_ascii=False),
        correct, wrong, total, accuracy, json.dumps(detail, ensure_ascii=False),
    )
    return {"accuracy": accuracy, "correct": correct, "wrong": wrong, "total": total, "detail": detail}


@router.get("/tests/{test_id}/submissions")
async def test_submissions(
    test_id: str,
    db: AsyncSession = Depends(get_db),
    current_user: AuthUser = Depends(get_current_user),
):
    """教师查看该测试全体学生成绩"""
    subs = await crud.get_test_submissions(db, test_id)
    items = []
    for s in subs:
        student = await crud.get_student(db, s.student_id)
        items.append({
            "student_id": s.student_id,
            "student_name": student.student_name if student else s.student_id,
            "accuracy": s.accuracy, "correct": s.correct_count,
            "wrong": s.wrong_count, "total": s.total_count,
            "submitted_at": s.submitted_at.strftime("%Y-%m-%d %H:%M:%S") if s.submitted_at else "",
        })
    return {"items": items}
