from __future__ import annotations

from app.core.config import Settings
from app.models.entities import UserAccount
from app.schemas.dtos import AiMessage, SupportPlanRequest
from app.services.ai import AiClient


class SupportPlanAgent:
    def __init__(self, settings: Settings):
        self.settings = settings
        self.ai = AiClient(settings)

    def create_plan(self, user: UserAccount, request: SupportPlanRequest) -> dict:
        model_name = self._model_name()
        try:
            plan = self.ai.complete(self._messages(user, request)).strip()
            status = "MODEL"
        except Exception:
            plan = self._fallback_plan(request)
            status = "FALLBACK"
        return {
            "plan_text": plan[:2400],
            "agent_status": status,
            "model_name": model_name,
        }

    def _messages(self, user: UserAccount, request: SupportPlanRequest) -> list[AiMessage]:
        return [
            AiMessage(
                role="system",
                content=(
                    "你是校园心理平台里的 SupportPlanAgent，负责生成简短、温和、可执行的自助支持计划。"
                    "你不能诊断疾病，不能替代专业心理咨询，也不要承诺疗效。"
                    "请围绕学生给出的主题，输出中文，包含：1个温和确认、3个今日可做步骤、1个本周小目标、"
                    "1句何时寻求人工帮助。若内容出现明显安全风险，优先建议联系可信任的人、辅导员或学校心理中心。"
                    "整体控制在 220 字以内，具体、可执行、不过度说教。"
                ),
            ),
            AiMessage(
                role="user",
                content=(
                    f"学生：{user.display_name or user.username}\n"
                    f"关注主题：{request.focusArea}\n"
                    f"补充背景：{request.context or '无'}"
                ),
            ),
        ]

    def _fallback_plan(self, request: SupportPlanRequest) -> str:
        focus = request.focusArea
        return (
            f"你正在关注“{focus}”，先把目标放小一点会更容易开始。"
            "今日可做：1. 写下最困扰的一件事和一个最小下一步；2. 安排 10 分钟散步、呼吸或整理桌面；"
            "3. 给一位可信任的人发一句近况。本周小目标：固定一个睡前或学习前的放松仪式。"
            "如果情绪持续影响睡眠、学习或安全，请及时联系辅导员、学校心理中心或提交人工咨询预约。"
        )

    def _model_name(self) -> str:
        provider = self.settings.ai_provider.lower()
        if provider == "openai":
            return self.settings.openai_model
        if provider == "ollama":
            return self.settings.ollama_model
        return "mock"
