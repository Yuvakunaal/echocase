"""The lesson register: what was drafted, who approved it, and what may still be used."""

import hashlib
import json
import re
from dataclasses import dataclass
from datetime import date

from psycopg import Connection, errors
from psycopg.types.json import Jsonb

HEADER = "EchoCase lesson"


class Refused(Exception):
    """The request breaks an approval rule."""


@dataclass(frozen=True)
class Lesson:
    lesson_id: str
    version: int
    content: dict
    text: str
    content_hash: str


def digest(text: str) -> str:
    return hashlib.sha256(text.strip().encode()).hexdigest()


def render(lesson_id: str, content: dict, policy_version: int, run_id: str) -> str:
    """The shared text. Record numbers stay in EchoCase behind one opaque reference."""
    bundle = json.dumps([run_id, sorted(content["evidence_ids"])])
    scope = "several parcels" if content["requires_multiple_parcels"] else "any number of parcels"
    return "\n".join([
        f"{HEADER} {lesson_id} v{content['version']}",
        f"Title: {content['title']}",
        f"Rule: {content['rule']}",
        f"Policy: {content['applies_to_policy']} version {policy_version}",
        f"Scope: orders with {scope}",
        f"Do not use when: {', '.join(content['exclusions'])}",
        f"Review by: {content['expires_on']}",
        f"Evidence reference: EV-{digest(bundle)[:12]} (records are kept in EchoCase)",
    ])


def parse(text: str) -> dict | None:
    match = re.fullmatch(
        rf"{HEADER} (\S+) v(\d+)\nTitle: (.+)\nRule: (.+)\nPolicy: (\S+) version (\d+)\n"
        r"Scope: orders with (.+)\nDo not use when: (.*)\nReview by: (\S+)\n"
        r"Evidence reference: (EV-[0-9a-f]{12}) .+",
        text.strip())
    if not match:
        return None
    lesson_id, version, title, rule, policy, policy_version, scope, excluded, review, ref = \
        match.groups()
    return {
        "lesson_id": lesson_id, "version": int(version), "title": title, "rule": rule,
        "policy": policy, "policy_version": int(policy_version),
        "requires_multiple_parcels": scope == "several parcels",
        "exclusions": [e for e in excluded.split(", ") if e],
        "expires_on": review, "evidence_reference": ref,
    }


def save_draft(db: Connection, lesson_id: str, content: dict, *, policy_version: int,
               run_id: str, status: str) -> Lesson:
    if status != "drafted":
        raise Refused("Only a draft that passed its challenge checks can be put up for approval")
    text = render(lesson_id, content, policy_version, run_id)
    lesson = Lesson(lesson_id, content["version"], content, text, digest(text))
    existing = find(db, lesson_id, lesson.version)
    if existing:
        if existing.content_hash != lesson.content_hash:
            raise Refused("A version cannot be changed. Save the edit as a new version")
        return existing
    db.execute(
        "INSERT INTO lessons (lesson_id, version, content, text, content_hash, run_id) "
        "VALUES (%s, %s, %s, %s, %s, %s)",
        (lesson_id, lesson.version, Jsonb(content), text, lesson.content_hash, run_id))
    db.commit()
    return lesson


def find(db: Connection, lesson_id: str, version: int) -> Lesson | None:
    row = db.execute(
        "SELECT lesson_id, version, content, text, content_hash FROM lessons "
        "WHERE lesson_id = %s AND version = %s", (lesson_id, version)).fetchone()
    return Lesson(*row) if row else None


def decide(db: Connection, lesson_id: str, version: int, content_hash: str, approver: str,
           role: str, approve: bool) -> None:
    """Record a policy owner's yes or no, for exactly the text that was shown."""
    if role != "policy_owner":
        raise Refused("Only a policy owner can approve a lesson")
    try:
        rows = db.execute(
            "SELECT version, content_hash FROM lessons WHERE lesson_id = %s FOR UPDATE",
            (lesson_id,)).fetchall()
        if dict(rows).get(version) != content_hash:
            raise Refused("That is not the text of this version")
        if version != max(v for v, _ in rows):
            raise Refused("A newer version exists")
        db.execute(
            "INSERT INTO lesson_approvals (lesson_id, version, content_hash, approver, approved) "
            "VALUES (%s, %s, %s, %s, %s)", (lesson_id, version, content_hash, approver, approve))
        db.commit()
    except errors.UniqueViolation as error:
        db.rollback()
        raise Refused("This version already has a decision") from error
    except Refused:
        db.rollback()
        raise


def why_unusable(db: Connection, lesson_id: str, version: int) -> str | None:
    """None if the lesson may be used today."""
    row = db.execute(
        "SELECT a.approved, a.content_hash = l.content_hash, l.content->>'expires_on', "
        "  EXISTS (SELECT 1 FROM lesson_revocations r WHERE (r.lesson_id, r.version) = "
        "          (l.lesson_id, l.version)), "
        "  EXISTS (SELECT 1 FROM lessons n WHERE n.lesson_id = l.lesson_id "
        "          AND n.version > l.version) "
        "FROM lessons l LEFT JOIN lesson_approvals a USING (lesson_id, version) "
        "WHERE l.lesson_id = %s AND l.version = %s", (lesson_id, version)).fetchone()
    if not row:
        return "unknown lesson"
    approved, same_text, expires_on, revoked, superseded = row
    if approved is None:
        return "not approved"
    if not (approved and same_text):
        return "rejected"
    if revoked:
        return "withdrawn"
    if superseded:
        return "replaced by a newer version"
    if date.fromisoformat(expires_on) < date.today():
        return "expired"
    return None


def is_publishable(db: Connection, text: str) -> bool:
    """True only for the exact text of an approved, current lesson."""
    rows = db.execute("SELECT lesson_id, version FROM lessons WHERE content_hash = %s",
                      (digest(text),)).fetchall()
    return any(why_unusable(db, *row) is None for row in rows)


def revoke(db: Connection, lesson_id: str, version: int, who: str, role: str,
           reason: str) -> list[str]:
    """Withdraw a lesson and return the runs that used it, for reassessment."""
    if role != "policy_owner":
        raise Refused("Only a policy owner can withdraw a lesson")
    db.execute(
        "INSERT INTO lesson_revocations (lesson_id, version, revoked_by, reason) "
        "VALUES (%s, %s, %s, %s)", (lesson_id, version, who, reason))
    db.commit()
    rows = db.execute(
        "SELECT run_id FROM lesson_uses WHERE lesson_id = %s AND version = %s ORDER BY run_id",
        (lesson_id, version)).fetchall()
    return [r[0] for r in rows]
