from datetime import datetime
from pathlib import Path
from typing import Annotated

from fastapi import APIRouter, Depends, File, HTTPException, Query, UploadFile
from fastapi.responses import FileResponse, StreamingResponse
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from app.agents.factory import agent_framework_status
from app.core.config import get_settings
from app.core.database import get_db
from app.core.security import current_user, hash_password, require_admin, verify_password
from app.models.entities import AppointmentRequest, ChatMessage, ChatSession, MoodCheckin, PsychologicalReport, SupportPlan, UserAccount
from app.schemas.dtos import AppointmentCreateRequest, AppointmentStatusUpdateRequest, ChangePasswordRequest, ChatRequest, KnowledgeIngestRequest, KnowledgeIngestResponse, KnowledgeSearchResultResponse, MoodCheckinRequest, RegisterRequest, SupportPlanRequest, authority
from app.services.chat import ChatService
from app.services.knowledge import KnowledgeService
from app.services.model_assets import finetuned_model_status
from app.services.mood_agent import MoodCheckinAgent
from app.services.support_plan_agent import SupportPlanAgent
from app.services.report import ReportService

router = APIRouter()


def mood_checkin_response(item: MoodCheckin, db: Session) -> dict:
    user = db.get(UserAccount, item.user_id)
    return {
        "id": item.id,
        "username": user.username if user else "",
        "displayName": user.display_name if user else "",
        "moodScore": item.mood_score,
        "tags": item.tags,
        "note": item.note,
        "agentSummary": item.agent_summary,
        "concernLevel": item.concern_level,
        "agentStatus": item.agent_status,
        "modelName": item.model_name,
        "createdAt": item.created_at,
    }


def support_plan_response(item: SupportPlan, db: Session) -> dict:
    user = db.get(UserAccount, item.user_id)
    return {
        "id": item.id,
        "username": user.username if user else "",
        "displayName": user.display_name if user else "",
        "focusArea": item.focus_area,
        "context": item.context,
        "planText": item.plan_text,
        "agentStatus": item.agent_status,
        "modelName": item.model_name,
        "createdAt": item.created_at,
    }

def appointment_response(item: AppointmentRequest, db: Session) -> dict:
    user = db.get(UserAccount, item.user_id)
    return {
        "id": item.id,
        "username": user.username if user else "",
        "displayName": user.display_name if user else "",
        "preferredTime": item.preferred_time,
        "contactMethod": item.contact_method,
        "contactValue": item.contact_value,
        "topic": item.topic,
        "status": item.status,
        "adminNote": item.admin_note,
        "createdAt": item.created_at,
        "updatedAt": item.updated_at,
    }

@router.get("/actuator/health")
def health():
    return {"status": "UP"}

@router.post("/api/register")
def register(request: RegisterRequest, db: Annotated[Session, Depends(get_db)]):
    existing = db.query(UserAccount).filter(UserAccount.username == request.username).first()
    if existing is not None:
        raise HTTPException(409, "用户名已存在，请换一个用户名")

    user = UserAccount(
        username=request.username,
        display_name=request.displayName,
        password_hash=hash_password(request.password),
    )
    user.roles = {"ROLE_USER"}
    db.add(user)
    try:
        db.commit()
    except IntegrityError as exc:
        db.rollback()
        raise HTTPException(409, "用户名已存在，请换一个用户名") from exc
    db.refresh(user)
    return {
        "id": user.id,
        "username": user.username,
        "displayName": user.display_name,
        "roles": [authority(role) for role in user.roles],
    }


@router.get("/api/profile")
def profile(user: Annotated[UserAccount, Depends(current_user)]):
    return {
        "id": user.id,
        "username": user.username,
        "displayName": user.display_name,
        "roles": [authority(role) for role in user.roles],
    }

@router.post("/api/account/password")
def change_password(
    request: ChangePasswordRequest,
    user: Annotated[UserAccount, Depends(current_user)],
    db: Annotated[Session, Depends(get_db)],
):
    if not verify_password(request.currentPassword, user.password_hash):
        raise HTTPException(400, "当前密码不正确")
    if verify_password(request.newPassword, user.password_hash):
        raise HTTPException(400, "新密码不能与当前密码相同")
    user.password_hash = hash_password(request.newPassword)
    db.add(user)
    db.commit()
    return {"status": "OK"}


@router.get("/api/sessions/me")
def my_sessions(user: Annotated[UserAccount, Depends(current_user)], db: Annotated[Session, Depends(get_db)]):
    sessions = (
        db.query(ChatSession)
        .filter(ChatSession.user_id == user.id)
        .order_by(ChatSession.updated_at.desc())
        .limit(50)
        .all()
    )
    result = []
    for session in sessions:
        message_count = db.query(ChatMessage).filter(ChatMessage.session_id == session.id).count()
        latest_message = (
            db.query(ChatMessage)
            .filter(ChatMessage.session_id == session.id)
            .order_by(ChatMessage.created_at.desc())
            .first()
        )
        latest_report = (
            db.query(PsychologicalReport)
            .filter(PsychologicalReport.session_id == session.id)
            .order_by(PsychologicalReport.created_at.desc())
            .first()
        )
        result.append(
            {
                "sessionId": session.public_id,
                "title": session.title,
                "messageCount": message_count,
                "createdAt": session.created_at,
                "updatedAt": session.updated_at,
                "riskLevel": latest_report.risk_level if latest_report else "NONE",
                "lastMessagePreview": (latest_message.content[:80] if latest_message else ""),
            }
        )
    return result


@router.get("/api/sessions/me/{session_id}")
def my_session_detail(
    session_id: str,
    user: Annotated[UserAccount, Depends(current_user)],
    db: Annotated[Session, Depends(get_db)],
):
    session = db.query(ChatSession).filter(ChatSession.public_id == session_id, ChatSession.user_id == user.id).first()
    if session is None:
        raise HTTPException(404, "Session not found")
    rows = db.query(ChatMessage).filter(ChatMessage.session_id == session.id).order_by(ChatMessage.created_at.asc()).all()
    return {
        "sessionId": session.public_id,
        "title": session.title,
        "messages": [{"role": row.role, "content": row.content, "createdAt": row.created_at} for row in rows],
    }


@router.post("/api/mood-checkins/me")
def create_my_mood_checkin(
    request: MoodCheckinRequest,
    user: Annotated[UserAccount, Depends(current_user)],
    db: Annotated[Session, Depends(get_db)],
):
    if "ROLE_ADMIN" in user.roles:
        raise HTTPException(403, "管理员账号不能提交学生情绪打卡")
    analysis = MoodCheckinAgent(get_settings()).analyze(user, request)
    item = MoodCheckin(
        user_id=user.id,
        mood_score=request.moodScore,
        note=request.note,
        agent_summary=analysis["agent_summary"],
        concern_level=analysis["concern_level"],
        agent_status=analysis["agent_status"],
        model_name=analysis["model_name"],
    )
    item.tags = request.tags
    db.add(item)
    db.commit()
    db.refresh(item)
    return mood_checkin_response(item, db)


@router.get("/api/mood-checkins/me")
def my_mood_checkins(user: Annotated[UserAccount, Depends(current_user)], db: Annotated[Session, Depends(get_db)]):
    rows = (
        db.query(MoodCheckin)
        .filter(MoodCheckin.user_id == user.id)
        .order_by(MoodCheckin.created_at.desc())
        .limit(30)
        .all()
    )
    return [mood_checkin_response(item, db) for item in rows]


@router.post("/api/support-plans/me")
def create_my_support_plan(
    request: SupportPlanRequest,
    user: Annotated[UserAccount, Depends(current_user)],
    db: Annotated[Session, Depends(get_db)],
):
    if "ROLE_ADMIN" in user.roles:
        raise HTTPException(403, "管理员账号不能生成学生自助支持计划")
    result = SupportPlanAgent(get_settings()).create_plan(user, request)
    item = SupportPlan(
        user_id=user.id,
        focus_area=request.focusArea,
        context=request.context,
        plan_text=result["plan_text"],
        agent_status=result["agent_status"],
        model_name=result["model_name"],
    )
    db.add(item)
    db.commit()
    db.refresh(item)
    return support_plan_response(item, db)


@router.get("/api/support-plans/me")
def my_support_plans(user: Annotated[UserAccount, Depends(current_user)], db: Annotated[Session, Depends(get_db)]):
    rows = (
        db.query(SupportPlan)
        .filter(SupportPlan.user_id == user.id)
        .order_by(SupportPlan.created_at.desc())
        .limit(30)
        .all()
    )
    return [support_plan_response(item, db) for item in rows]

@router.post("/api/appointments/me")
def create_my_appointment(
    request: AppointmentCreateRequest,
    user: Annotated[UserAccount, Depends(current_user)],
    db: Annotated[Session, Depends(get_db)],
):
    if "ROLE_ADMIN" in user.roles:
        raise HTTPException(403, "管理员账号不能提交学生预约")
    item = AppointmentRequest(
        user_id=user.id,
        preferred_time=request.preferredTime,
        contact_method=request.contactMethod,
        contact_value=request.contactValue,
        topic=request.topic,
        status="PENDING",
    )
    db.add(item)
    db.commit()
    db.refresh(item)
    return appointment_response(item, db)


@router.get("/api/appointments/me")
def my_appointments(user: Annotated[UserAccount, Depends(current_user)], db: Annotated[Session, Depends(get_db)]):
    rows = (
        db.query(AppointmentRequest)
        .filter(AppointmentRequest.user_id == user.id)
        .order_by(AppointmentRequest.created_at.desc())
        .limit(50)
        .all()
    )
    return [appointment_response(item, db) for item in rows]

@router.post("/api/chat/stream")
async def chat_stream(
    request: ChatRequest,
    user: Annotated[UserAccount, Depends(current_user)],
    db: Annotated[Session, Depends(get_db)],
):
    if "ROLE_ADMIN" in user.roles:
        raise HTTPException(403, "管理员账号只能查看后台记录，不能发起学生对话。")
    service = ChatService(db, get_settings())
    return StreamingResponse(service.stream_chat(user, request), media_type="text/event-stream")


@router.get("/api/agent/status")
def agent_status(user: Annotated[UserAccount, Depends(current_user)]):
    settings = get_settings()
    provider = settings.ai_provider.lower()
    model = settings.ollama_model if provider == "ollama" else settings.openai_model if provider == "openai" else "mock"
    return {
        "provider": provider,
        "model": model,
        "realModelEnabled": provider in {"ollama", "openai"},
        "agentFramework": agent_framework_status(settings),
        "finetunedModel": finetuned_model_status(settings),
        "agents": [
            {"name": "MemoryAgent", "status": "READY", "description": "短期上下文与长期记忆摘要"},
            {"name": "SupervisorAgent", "status": "READY", "description": "意图识别与路由"},
            {"name": "KnowledgeAgent", "status": "READY", "description": "RAG 检索与证据补充"},
            {"name": "RiskGuardianAgent", "status": "READY", "description": "心理风险识别与分级"},
            {"name": "CompanionAgent", "status": "READY", "description": "普通陪伴式回复"},
            {"name": "CounselorAgent", "status": "READY", "description": "咨询式支持回复"},
        ],
        "loop": {"type": "bounded", "maxSteps": 8},
    }


@router.get("/api/reports/me")
def my_reports(user: Annotated[UserAccount, Depends(current_user)], db: Annotated[Session, Depends(get_db)]):
    return ReportService(db).latest_reports(user.id)


@router.get("/api/admin/sessions")
def admin_sessions(_: Annotated[UserAccount, Depends(require_admin)], db: Annotated[Session, Depends(get_db)]):
    sessions = (
        db.query(ChatSession)
        .join(UserAccount, ChatSession.user_id == UserAccount.id)
        .order_by(ChatSession.updated_at.desc())
        .limit(100)
        .all()
    )
    result = []
    for session in sessions:
        student = db.get(UserAccount, session.user_id)
        if student is None or "ROLE_USER" not in student.roles or "ROLE_ADMIN" in student.roles:
            continue
        message_count = db.query(ChatMessage).filter(ChatMessage.session_id == session.id).count()
        latest_user_message = (
            db.query(ChatMessage)
            .filter(ChatMessage.session_id == session.id, ChatMessage.role == "USER")
            .order_by(ChatMessage.created_at.desc())
            .first()
        )
        latest_message = latest_user_message or (
            db.query(ChatMessage)
            .filter(ChatMessage.session_id == session.id)
            .order_by(ChatMessage.created_at.desc())
            .first()
        )
        latest_report = (
            db.query(PsychologicalReport)
            .filter(PsychologicalReport.session_id == session.id)
            .order_by(PsychologicalReport.created_at.desc())
            .first()
        )
        result.append(
            {
                "sessionId": session.public_id,
                "title": session.title,
                "username": student.username,
                "displayName": student.display_name,
                "messageCount": message_count,
                "createdAt": session.created_at,
                "updatedAt": session.updated_at,
                "riskLevel": latest_report.risk_level if latest_report else "NONE",
                "lastMessagePreview": latest_message.content[:120] if latest_message else "",
            }
        )
    return result


@router.get("/api/admin/reports")
def admin_reports(_: Annotated[UserAccount, Depends(require_admin)], db: Annotated[Session, Depends(get_db)]):
    return ReportService(db).latest_reports()

@router.get("/api/admin/students")
def admin_students(_: Annotated[UserAccount, Depends(require_admin)], db: Annotated[Session, Depends(get_db)]):
    users = db.query(UserAccount).order_by(UserAccount.created_at.desc()).all()
    result = []
    for student in users:
        roles = student.roles
        if "ROLE_USER" not in roles or "ROLE_ADMIN" in roles:
            continue
        session_count = db.query(ChatSession).filter(ChatSession.user_id == student.id).count()
        report_query = db.query(PsychologicalReport).filter(PsychologicalReport.user_id == student.id)
        report_count = report_query.count()
        high_risk_count = report_query.filter(PsychologicalReport.risk_level == "HIGH").count()
        last_session = (
            db.query(ChatSession)
            .filter(ChatSession.user_id == student.id)
            .order_by(ChatSession.updated_at.desc())
            .first()
        )
        result.append(
            {
                "id": student.id,
                "username": student.username,
                "displayName": student.display_name,
                "createdAt": student.created_at,
                "sessionCount": session_count,
                "reportCount": report_count,
                "highRiskCount": high_risk_count,
                "lastActiveAt": last_session.updated_at if last_session else None,
            }
        )
    return result


@router.get("/api/admin/students/{username}/conversations")
def admin_student_conversations(
    username: str,
    _: Annotated[UserAccount, Depends(require_admin)],
    db: Annotated[Session, Depends(get_db)],
):
    student = db.query(UserAccount).filter(UserAccount.username == username).first()
    if student is None or "ROLE_USER" not in student.roles or "ROLE_ADMIN" in student.roles:
        raise HTTPException(404, "Student not found")
    sessions = (
        db.query(ChatSession)
        .filter(ChatSession.user_id == student.id)
        .order_by(ChatSession.updated_at.desc())
        .limit(100)
        .all()
    )
    result_sessions = []
    for session in sessions:
        messages = (
            db.query(ChatMessage)
            .filter(ChatMessage.session_id == session.id)
            .order_by(ChatMessage.created_at.asc())
            .all()
        )
        latest_report = (
            db.query(PsychologicalReport)
            .filter(PsychologicalReport.session_id == session.id)
            .order_by(PsychologicalReport.created_at.desc())
            .first()
        )
        result_sessions.append(
            {
                "sessionId": session.public_id,
                "title": session.title,
                "createdAt": session.created_at,
                "updatedAt": session.updated_at,
                "messageCount": len(messages),
                "riskLevel": latest_report.risk_level if latest_report else "NONE",
                "messages": [
                    {"role": row.role, "content": row.content, "createdAt": row.created_at}
                    for row in messages
                ],
            }
        )
    return {
        "username": student.username,
        "displayName": student.display_name,
        "sessionCount": len(result_sessions),
        "sessions": result_sessions,
    }


@router.get("/api/admin/mood-checkins")
def admin_mood_checkins(_: Annotated[UserAccount, Depends(require_admin)], db: Annotated[Session, Depends(get_db)]):
    rows = db.query(MoodCheckin).order_by(MoodCheckin.created_at.desc()).limit(100).all()
    return [mood_checkin_response(item, db) for item in rows]


@router.get("/api/admin/support-plans")
def admin_support_plans(_: Annotated[UserAccount, Depends(require_admin)], db: Annotated[Session, Depends(get_db)]):
    rows = db.query(SupportPlan).order_by(SupportPlan.created_at.desc()).limit(100).all()
    return [support_plan_response(item, db) for item in rows]

@router.get("/api/admin/appointments")
def admin_appointments(_: Annotated[UserAccount, Depends(require_admin)], db: Annotated[Session, Depends(get_db)]):
    rows = db.query(AppointmentRequest).order_by(AppointmentRequest.created_at.desc()).limit(100).all()
    return [appointment_response(item, db) for item in rows]


@router.post("/api/admin/appointments/{appointment_id}/status")
def update_admin_appointment_status(
    appointment_id: int,
    request: AppointmentStatusUpdateRequest,
    _: Annotated[UserAccount, Depends(require_admin)],
    db: Annotated[Session, Depends(get_db)],
):
    item = db.get(AppointmentRequest, appointment_id)
    if item is None:
        raise HTTPException(404, "Appointment not found")
    item.status = request.status
    item.admin_note = request.adminNote
    item.updated_at = datetime.utcnow()
    db.add(item)
    db.commit()
    db.refresh(item)
    return appointment_response(item, db)

@router.get("/api/admin/excel-records")
def admin_excel(_: Annotated[UserAccount, Depends(require_admin)], db: Annotated[Session, Depends(get_db)]):
    return ReportService(db).excel_records()


@router.get("/api/admin/excel-ledger")
def admin_excel_ledger(_: Annotated[UserAccount, Depends(require_admin)]):
    settings = get_settings()
    path = Path(settings.excel_path)
    if not path.is_absolute():
        path = settings.project_root / path
    if not path.exists():
        raise HTTPException(404, "Excel ledger not found")
    return FileResponse(
        path,
        filename=path.name,
        media_type="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
    )


@router.get("/api/admin/alerts")
def admin_alerts(_: Annotated[UserAccount, Depends(require_admin)], db: Annotated[Session, Depends(get_db)]):
    return ReportService(db).alert_records()


@router.get("/api/admin/tool-jobs")
def admin_tool_jobs(_: Annotated[UserAccount, Depends(require_admin)], db: Annotated[Session, Depends(get_db)]):
    return ReportService(db).tool_jobs()


@router.get("/api/admin/dead-letters")
def admin_dead_letters(_: Annotated[UserAccount, Depends(require_admin)], db: Annotated[Session, Depends(get_db)]):
    return ReportService(db).dead_letters()


@router.get("/api/admin/conversations/{session_id}")
def admin_conversation(session_id: str, _: Annotated[UserAccount, Depends(require_admin)], db: Annotated[Session, Depends(get_db)]):
    try:
        return ReportService(db).conversation(session_id)
    except ValueError as exc:
        raise HTTPException(404, str(exc)) from exc


@router.post("/api/admin/knowledge")
def ingest_knowledge(
    request: KnowledgeIngestRequest,
    _: Annotated[UserAccount, Depends(require_admin)],
    db: Annotated[Session, Depends(get_db)],
):
    try:
        chunks = KnowledgeService(db, get_settings()).ingest(request.source, request.content)
    except ValueError as exc:
        raise HTTPException(400, str(exc)) from exc
    return KnowledgeIngestResponse(source=request.source, chunks=chunks)


@router.get("/api/admin/knowledge/status")
def knowledge_status(_: Annotated[UserAccount, Depends(require_admin)], db: Annotated[Session, Depends(get_db)]):
    return KnowledgeService(db, get_settings()).status()


@router.get("/api/admin/knowledge/search")
def search_knowledge(
    q: Annotated[str, Query(min_length=1)],
    _: Annotated[UserAccount, Depends(require_admin)],
    db: Annotated[Session, Depends(get_db)],
    top_k: Annotated[int, Query(ge=1, le=10)] = 5,
):
    query = q.strip()
    if not query:
        raise HTTPException(400, "检索问题不能为空")
    results = KnowledgeService(db, get_settings()).retrieve(query, top_k)
    return [
        KnowledgeSearchResultResponse(
            chunkId=item.chunk_id,
            source=item.source,
            content=item.content,
            score=item.score,
        )
        for item in results
    ]


@router.post("/api/admin/knowledge/rebuild-vector")
def rebuild_knowledge_vector(_: Annotated[UserAccount, Depends(require_admin)], db: Annotated[Session, Depends(get_db)]):
    try:
        indexed = KnowledgeService(db, get_settings()).rebuild_vector_index()
    except RuntimeError as exc:
        raise HTTPException(503, str(exc)) from exc
    return {"indexedChunks": indexed}


@router.post("/api/admin/knowledge/backup")
def backup_knowledge_vector(_: Annotated[UserAccount, Depends(require_admin)], db: Annotated[Session, Depends(get_db)]):
    try:
        snapshot = KnowledgeService(db, get_settings()).backup_vector_index()
    except RuntimeError as exc:
        raise HTTPException(503, str(exc)) from exc
    return {"snapshot": snapshot}


@router.post("/api/admin/knowledge/file")
async def ingest_file(
    _: Annotated[UserAccount, Depends(require_admin)],
    db: Annotated[Session, Depends(get_db)],
    file: UploadFile = File(...),
):
    source = file.filename or "uploaded-file"
    try:
        chunks = KnowledgeService(db, get_settings()).ingest_file(source, await file.read())
    except ValueError as exc:
        raise HTTPException(400, str(exc)) from exc
    return KnowledgeIngestResponse(source=source, chunks=chunks)
