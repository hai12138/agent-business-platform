"""CR-ANALYST-CHAT-ROUTING-20261215: the light call that decides "reply" or "analyze".

One short Chinese prompt, the last few messages and the current one: no schema, no directory
catalog, no draft body. The answer is `{"route":"reply","text":"…"}` only for a pure greeting,
small talk or a question about using the assistant; anything with business information, or any
doubt, is `{"route":"analyze"}`. Anything this module cannot read as one of the two is "analyze":
the full analysis then runs exactly as it always did."""

from __future__ import annotations

import json
from typing import Any, Literal

from pydantic import BaseModel, ConfigDict, Field, ValidationError

REPLY_MAX_CHARS = 800
HISTORY_MESSAGES = 6
MESSAGE_CLIP = 1200

SYSTEM_PROMPT = (
    "你是本平台的“业务分析助手”。用户用自然语言描述一个业务，你帮他整理成可确认的业务草稿："
    "表单、状态、流程步骤和办理人，用户确认后才会写入。\n"
    "现在只做一件事：判断下面“当前消息”是否需要完整的业务分析。\n"
    "规则：\n"
    "1. 只要消息里有任何业务信息、需求、修改、补充、对上一个问题的回答、确认或同意，"
    '或者你不确定，一律输出 {"route":"analyze"}。'
    "想修改或询问能否修改业务的任何内容（名称、字段、步骤、办理人、状态等），"
    "例如“我想改一下业务名称，可以吗”“能不能加一个审批人”，也属于修改，输出 analyze。\n"
    "2. 只有纯问候、闲聊，或询问“怎么用这个助手/现在这一步该做什么”时，才输出 "
    '{"route":"reply","text":"…"}。text 用简洁的中文回复，尽量不超过200字，'
    "并引导用户描述要做的业务（例如：谁在什么场景下要办理什么事、大致经过哪些步骤）。"
    "不要声称已经修改、保存或生成了任何业务内容，也不要向用户追问业务细节。\n"
    "3. 只输出一个 JSON 对象，不要 Markdown，不要解释。"
)


class _Reply(BaseModel):
    model_config = ConfigDict(extra="forbid")
    route: Literal["reply"]
    text: str = Field(min_length=1, max_length=2000)


class _Analyze(BaseModel):
    model_config = ConfigDict(extra="forbid")
    route: Literal["analyze"]


def _clip(text: str) -> str:
    return text if len(text) <= MESSAGE_CLIP else text[:MESSAGE_CLIP] + "…"


def route_messages(context: dict[str, Any]) -> list[dict[str, str]]:
    """Business name, whether a draft exists, the last messages and the current one."""
    draft = context.get("authoritative_draft") or {}
    metadata = draft.get("metadata") if isinstance(draft, dict) else None
    name = metadata.get("name") if isinstance(metadata, dict) else None
    has_draft = (
        any(draft.get(key) for key in ("nodes", "fields", "states", "edges"))
        if isinstance(draft, dict)
        else False
    )
    current = context.get("message") or {}
    history = [
        item
        for item in (context.get("conversation_history") or ())
        if isinstance(item, dict) and item.get("id") != current.get("id")
    ][-HISTORY_MESSAGES:]
    payload = {
        "业务名称": name if isinstance(name, str) else "",
        "已有业务草稿": has_draft,
        "最近对话": [
            {
                "角色": "用户" if item.get("role") == "user" else "助手",
                "内容": _clip(str(item.get("text", ""))),
            }
            for item in history
        ],
        "当前消息": _clip(str(current.get("text", ""))),
    }
    return [
        {"role": "system", "content": SYSTEM_PROMPT},
        {"role": "user", "content": json.dumps(payload, ensure_ascii=False)},
    ]


def parse_route(text: str) -> dict[str, Any] | None:
    """The answer as stored output, or None when it is not a clean reply/analyze verdict."""
    try:
        value = json.loads(text)
        if not isinstance(value, dict):
            return None
        if value.get("route") == "reply":
            reply = _Reply.model_validate(value)
            clean = reply.text.strip()
            if not clean or len(clean) > REPLY_MAX_CHARS:
                return None
            return {"kind": "questions", "questions": [clean]}
        _Analyze.model_validate(value)
        return {"kind": "analyze"}
    except (ValueError, ValidationError):
        return None
