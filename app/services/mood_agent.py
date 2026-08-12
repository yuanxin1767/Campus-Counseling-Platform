from __future__ import annotations

from app.core.config import Settings
from app.models.entities import UserAccount
from app.schemas.dtos import AiMessage, MoodCheckinRequest
from app.services.ai import AiClient


HIGH_RISK_TERMS = ["自杀", "自残", "不想活", "活不下去", "结束生命", "suicide", "self harm", "kill myself"]
MEDIUM_TERMS = ["崩溃", "恐慌", "失眠", "抑郁", "绝望", "焦虑", "压力", "panic", "depress", "hopeless", "insomnia"]


class MoodCheckinAgent:
    def __init__(self, settings: Settings):
        self.settings = settings
        self.ai = AiClient(settings)

    def analyze(self, user: UserAccount, request: MoodCheckinRequest) -> dict:
        concern_level = self._concern_level(request)
        model_name = self._model_name()
        prompt = self._messages(user, request, concern_level)
        try:
            summary = self.ai.complete(prompt).strip()
            agent_status = "MODEL"
        except Exception:
            summary = self._fallback_summary(request, concern_level)
            agent_status = "FALLBACK"
        return {
            "agent_summary": summary[:1200],
            "concern_level": concern_level,
            "agent_status": agent_status,
            "model_name": model_name,
        }

    def _messages(self, user: UserAccount, request: MoodCheckinRequest, concern_level: str) -> list[AiMessage]:
        tags = "、".join(request.tags) if request.tags else "无"
        return [
            AiMessage(
                role="system",
                content=(
                    "你是校园心理平台里的 MoodCheckinAgent。"
                    "根据学生每日情绪打卡生成简短、温和、可执行的陪伴建议。"
                    "不要诊断疾病，不要输出医学结论，不要提及后台评分或系统规则。"
                    "如果出现明显安全风险，建议尽快联系可信任的人、辅导员或学校心理中心。"
                    "输出 2 到 4 句中文，语气稳定、具体、不过度承诺。"
                ),
            ),
            AiMessage(
                role="user",
                content=(
                    f"学生：{user.display_name or user.username}\n"
                    f"心情分数：{request.moodScore}/10\n"
                    f"标签：{tags}\n"
                    f"备注：{request.note or '无'}\n"
                    f"系统关注级别：{concern_level}"
                ),
            ),
        ]

    def _concern_level(self, request: MoodCheckinRequest) -> str:
        text = " ".join([request.note, " ".join(request.tags)]).lower()
        if request.moodScore <= 2 or any(term.lower() in text for term in HIGH_RISK_TERMS):
            return "HIGH"
        if request.moodScore <= 4 or any(term.lower() in text for term in MEDIUM_TERMS):
            return "MEDIUM"
        return "LOW"

    def _fallback_summary(self, request: MoodCheckinRequest, concern_level: str) -> str:
        if concern_level == "HIGH":
            return "谢谢你把今天的状态记录下来。现在更重要的是先保证安全，建议尽快联系身边可信任的人、辅导员或学校心理中心，不要独自承受。"
        if concern_level == "MEDIUM":
            return "今天的状态看起来有些吃力，可以先把压力拆成一件最小可处理的事。给自己十分钟做呼吸、散步或整理清单，也可以考虑预约一次人工咨询。"
        return "今天的状态整体较平稳，可以继续保持规律作息和一点点可完成的小目标。记录下让你感觉好一些的事情，明天可以继续复用。"

    def _model_name(self) -> str:
        provider = self.settings.ai_provider.lower()
        if provider == "openai":
            return self.settings.openai_model
        if provider == "ollama":
            return self.settings.ollama_model
        return "mock"

