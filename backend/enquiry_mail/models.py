"""Data passed between the parts of the service."""
from __future__ import annotations

from enum import Enum
from typing import Literal

from pydantic import BaseModel, Field


class State(str, Enum):
    UNPROCESSED = "unprocessed"  # the check did not return this item
    VERIFIED = "verified"  # stated, and the evidence passed every check in code
    CONDITIONAL = "conditional"  # stated, but approximate or subject to change
    CONFLICTING = "conflicting"  # two sources disagree
    UNCLEAR = "unclear"  # mentioned, but the evidence did not pass
    MISSING = "missing"
    PENDING_DOCUMENT = "pending_document_review"  # may be in a file nobody has read
    NOT_APPLICABLE = "not_applicable"
    NOT_CHECKED = "not_checked"  # internal items: a person has to look


STATE_LABELS = {
    State.UNPROCESSED: "Not processed", State.VERIFIED: "Found", State.CONDITIONAL: "Conditional",
    State.CONFLICTING: "Conflicting", State.UNCLEAR: "Unclear", State.MISSING: "Missing",
    State.PENDING_DOCUMENT: "Look in attachment", State.NOT_APPLICABLE: "Not applicable", State.NOT_CHECKED: "Not checked",
}

# Only these settle a mandatory item.
SETTLED = {State.VERIFIED, State.NOT_APPLICABLE}


class Evidence(BaseModel):
    source_type: Literal["email", "attachment", "person"]
    message_id: str | None = None
    attachment_id: str | None = None
    filename: str | None = None
    page: int | None = None
    sheet: str | None = None
    cell: str | None = None
    quote: str = ""


class Segment(BaseModel):
    """A piece of a document with its position."""
    text: str
    page: int | None = None
    sheet: str | None = None
    cell: str | None = None


class Document(BaseModel):
    id: str
    message_id: str | None = None
    filename: str
    mime_type: str = ""
    size: int = 0
    # read: all text extracted. partial: some of it. unreadable/unsupported/link: a person must look.
    status: Literal["read", "partial", "unreadable", "unsupported", "link", "ignored"] = "unreadable"
    reason: str = ""
    document_type: str = "other"
    segments: list[Segment] = Field(default_factory=list)
    details: dict = Field(default_factory=dict)
    # Scans and images only: passed to the AI, never stored or returned by the API.
    binary_b64: str | None = Field(default=None, exclude=True, repr=False)


class Message(BaseModel):
    id: str
    from_name: str = ""
    from_email: str = ""
    to: list[str] = Field(default_factory=list)
    cc: list[str] = Field(default_factory=list)
    reply_to: str = ""
    date: str = ""
    subject: str = ""
    text: str = ""  # what this person wrote, without quoted history or signature
    forwarded: str = ""  # a forwarded email that is not otherwise in the thread
    signature: str = ""
    ours: bool = False
    rfc_message_id: str = ""
    references: str = ""


class Conversation(BaseModel):
    thread_id: str
    account: str = ""
    subject: str = ""
    source: Literal["gmail_api", "gmail_page", "pasted"] = "pasted"
    messages: list[Message] = Field(default_factory=list)
    documents: list[Document] = Field(default_factory=list)
    # Anything that means the whole conversation was not read.
    gaps: list[str] = Field(default_factory=list)
    unread_messages: bool = False  # the Gmail page showed messages that could not be read


class Claim(BaseModel):
    """One finding proposed by the AI or by the built-in rules, before it is checked."""
    item_id: str
    claim: Literal["stated", "conditional", "conflicting", "not_stated", "in_unread_attachment", "not_applicable", "mentioned"]  # mentioned: only from the built-in rules
    value: str = ""
    unit: str = ""
    confidence: float = Field(default=0.0, ge=0, le=1)
    evidence: list[Evidence] = Field(default_factory=list)
    reason: str = ""


class Extraction(BaseModel):
    """Everything an extractor returns. Nothing here is trusted yet."""
    is_enquiry: bool
    checklists: list[str] = Field(default_factory=list)
    summary: str = ""
    contact_name: str = ""
    topic: str = ""
    language: str = "en"
    claims: list[Claim] = Field(default_factory=list)
    problems: list[str] = Field(default_factory=list)


class Finding(BaseModel):
    field_id: str
    label: str
    checklist: str
    category: str
    visibility: Literal["client", "internal"]
    required: bool
    value: str = ""
    unit: str = ""
    status: State
    status_label: str = ""
    confidence: float = 0.0
    evidence: list[Evidence] = Field(default_factory=list)
    verified_by: Literal["code", "person", "none"] = "none"
    note: str = ""
    question: str = ""
    already_asked: bool = False
    hold_question: bool = False  # the answer may already be in the thread, so it is not ticked by default


class Completeness(BaseModel):
    """Worked out from the findings only. The questions someone ticks never change it."""
    state: Literal["complete", "incomplete", "undetermined"]
    mandatory_missing: list[str] = Field(default_factory=list)
    outstanding: list[str] = Field(default_factory=list)
    reasons: list[str] = Field(default_factory=list)


class Assessment(BaseModel):
    id: str
    thread_id: str
    account: str = ""
    checklist_version: str
    created_at: str
    is_enquiry: bool
    checklists: list[str] = Field(default_factory=list)
    checklist_labels: list[str] = Field(default_factory=list)
    summary: str = ""
    contact_name: str = ""
    company: str = ""
    project_name: str = ""  # only when the customer labels it, such as "Name of work: ..."
    topic: str = ""
    language: str = "en"
    sender: str = ""
    subject: str = ""
    processing: Literal["complete", "incomplete"] = "complete"
    problems: list[str] = Field(default_factory=list)
    findings: list[Finding] = Field(default_factory=list)
    completeness: Completeness
    readiness: dict[str, dict[str, int]] = Field(default_factory=dict)
    suggested_questions: list[str] = Field(default_factory=list)
    internal_tasks: list[str] = Field(default_factory=list)
    documents: list[dict] = Field(default_factory=list)
    gaps: list[str] = Field(default_factory=list)
    notices: list[str] = Field(default_factory=list)
    engine: dict = Field(default_factory=dict)
    source: str = ""

    def finding(self, field_id: str) -> Finding | None:
        return next((f for f in self.findings if f.field_id == field_id), None)


class Issue(BaseModel):
    code: str
    severity: Literal["block", "warn"]
    message: str


class Reply(BaseModel):
    text: str
    kind: Literal["missing_information", "complete", "acknowledgement", "follow_up", "none"]
    mode: Literal["template", "ai", "manual", "none"]
    route_reasons: list[str] = Field(default_factory=list)
    selected: list[str] = Field(default_factory=list)
    issues: list[Issue] = Field(default_factory=list)
    # "ready" means it passed the checks. It is never approval: only a person approves.
    state: Literal["ready_for_review", "needs_manual_review", "none"] = "ready_for_review"
    blanks: list[str] = Field(default_factory=list)
    notice: str = ""
