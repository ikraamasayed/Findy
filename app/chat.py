"""Queries for the case chat, kept out of the routes so they can be tested.

Access is by token and nothing else:
- a thread token opens one thread, for the finder who holds it;
- the owner's case token opens every thread on that case.

A token that does not belong to the case is refused, which is what stops a
finder reading another finder's conversation.
"""

import secrets

from sqlmodel import Session, select

from app.chat_models import ChatMessage, ChatThread
from app.models import Case


def open_thread(
    session: Session,
    case: Case,
    *,
    finder_name: str = "",
    finder_phone: str = "",
    first_message: str = "",
) -> ChatThread:
    """Start a conversation from a sighting, with the sighting as its first line."""
    thread = ChatThread(
        case_id=case.id or 0,
        token=secrets.token_urlsafe(16),
        finder_name=finder_name.strip(),
        finder_phone=finder_phone.strip(),
    )
    session.add(thread)
    session.commit()
    session.refresh(thread)
    if first_message.strip():
        add_message(session, thread, body=first_message, from_owner=False)
    return thread


def add_message(
    session: Session, thread: ChatThread, *, body: str, from_owner: bool
) -> ChatMessage:
    message = ChatMessage(
        thread_id=thread.id or 0,
        from_owner=from_owner,
        body=body.strip()[:1000],
    )
    session.add(message)
    session.commit()
    session.refresh(message)
    return message


def thread_by_token(session: Session, token: str) -> ChatThread | None:
    return session.exec(select(ChatThread).where(ChatThread.token == token)).first()


def threads_for_case(session: Session, case: Case) -> list[ChatThread]:
    statement = (
        select(ChatThread)
        .where(ChatThread.case_id == case.id)
        .order_by(ChatThread.created_at.desc())
    )
    return list(session.exec(statement).all())


def messages_for(session: Session, thread: ChatThread) -> list[ChatMessage]:
    statement = (
        select(ChatMessage)
        .where(ChatMessage.thread_id == thread.id)
        .order_by(ChatMessage.created_at)
    )
    return list(session.exec(statement).all())


def last_message(session: Session, thread: ChatThread) -> ChatMessage | None:
    statement = (
        select(ChatMessage)
        .where(ChatMessage.thread_id == thread.id)
        .order_by(ChatMessage.created_at.desc())
        .limit(1)
    )
    return session.exec(statement).first()


def report_thread(session: Session, thread: ChatThread, note: str = "") -> ChatThread:
    """A report is stored, not just flagged in a log line."""
    thread.reported = True
    thread.report_note = note.strip()[:300]
    session.add(thread)
    session.commit()
    session.refresh(thread)
    return thread


def report_message(session: Session, message: ChatMessage, note: str = "") -> ChatMessage:
    message.reported = True
    message.report_note = note.strip()[:300]
    session.add(message)
    session.commit()
    session.refresh(message)
    return message


def reported_threads(session: Session) -> list[ChatThread]:
    """Everything anyone has reported, for the moderation view."""
    statement = (
        select(ChatThread)
        .where(ChatThread.reported == True)  # noqa: E712 - SQL, not Python
        .order_by(ChatThread.created_at.desc())
    )
    return list(session.exec(statement).all())
