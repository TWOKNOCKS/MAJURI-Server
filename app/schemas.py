from datetime import date, datetime
from enum import StrEnum
from typing import Annotated, Literal
from uuid import UUID
from pydantic import BaseModel, ConfigDict, Field, StringConstraints, model_validator

Text = Annotated[str, StringConstraints(max_length=12000)]
ShortText = Annotated[str, StringConstraints(max_length=120)]
MessageText = Annotated[str, StringConstraints(min_length=1, max_length=2000, strip_whitespace=True)]
Token = Annotated[str, StringConstraints(min_length=32, max_length=128)]
Version = Annotated[int, Field(ge=0)]

class Input(BaseModel):
    model_config = ConfigDict(extra="forbid", str_strip_whitespace=True)

class Mood(StrEnum):
    happy="happy"
    calm="calm"
    tired="tired"
    sad="sad"
    angry="angry"
    anxious="anxious"
    surprised="surprised"
    neutral="neutral"

class Topic(StrEnum):
    opinion="opinion"
    refusal="refusal"
    apology="apology"
    gratitude="gratitude"
    hurt="hurt"
    custom="custom"

Format = Literal["text", "audio", "video"]

class UserOut(BaseModel):
    id: UUID
    ai_consent: bool
    created_at: datetime

class SessionOut(BaseModel):
    user: UserOut
    access_token: str
    refresh_token: str
    token_type: Literal["bearer"] = "bearer"
    expires_in: int

class RefreshIn(Input):
    refresh_token: Token

class ConsentIn(Input):
    allow_external_ai: bool

class MoodIn(Input):
    local_date: date
    mood: Mood
    note: Annotated[str, StringConstraints(max_length=2000)] = ""

class MoodOut(MoodIn):
    id: UUID
    created_at: datetime
    updated_at: datetime

class ConversationIn(Input):
    kind: Literal["reflection", "practice"]
    topic: Topic | None = None
    target: ShortText = ""
    custom_topic: ShortText = ""
    client_id: UUID | None = None
    external_ai: bool = False
    local_date: date

    @model_validator(mode="after")
    def enforce_topic(self):
        if self.kind == "practice" and self.topic is None:
            raise ValueError("Practice requires a topic")
        if self.kind == "reflection" and (self.topic or self.target or self.custom_topic):
            raise ValueError("Reflection cannot specify a role")
        if self.topic == Topic.custom and not self.custom_topic.strip():
            raise ValueError("Custom topic requires a description")
        return self

class MessageIn(Input):
    client_message_id: UUID
    text: MessageText

class MessageOut(BaseModel):
    id: UUID
    seq: int
    role: Literal["user","guide"]
    text: str
    provider: Literal["user","local","openai"]
    created_at: datetime

class ConversationOut(BaseModel):
    id: UUID
    kind: Literal["reflection","practice"]
    topic: Topic | None
    custom_topic: str
    target: str
    external_ai: bool
    state: Literal["active","finished"]
    reflection: str
    version: int
    local_date: date
    created_at: datetime
    updated_at: datetime
    messages: list[MessageOut]

class TurnOut(BaseModel):
    conversation_id: UUID
    version: int
    messages: list[MessageOut]

class FinishIn(Input):
    reflection: Annotated[str, StringConstraints(min_length=1,max_length=12000,strip_whitespace=True)]
    version: Version

class MediaOut(BaseModel):
    id: UUID
    format: Literal["audio","video"]
    content_type: str
    size_bytes: int
    created_at: datetime

class LetterCreate(Input):
    client_id: UUID | None = None
    format: Format = "text"
    recipient: ShortText = ""
    body: Text = ""
    media_id: UUID | None = None
    local_date: date

    @model_validator(mode="after")
    def check_media(self):
        if self.format=="text" and self.media_id is not None:
            raise ValueError("Text letters do not attach media")
        return self

class LetterUpdate(Input):
    version: Version
    format: Format
    recipient: ShortText = ""
    body: Text = ""
    media_id: UUID | None = None
    local_date: date

    @model_validator(mode="after")
    def check_media(self):
        if self.format=="text" and self.media_id is not None:
            raise ValueError("Text letters do not attach media")
        return self

class LetterOut(BaseModel):
    id: UUID
    format: Format
    recipient: str
    body: str
    media_id: UUID | None
    status: Literal["draft","saved"]
    version: int
    local_date: date
    created_at: datetime
    updated_at: datetime
    saved_at: datetime | None

class SaveIn(Input):
    version: Version

class ShareIn(Input):
    confirm_share: Literal[True]
    expires_in_hours: Annotated[int, Field(ge=1, le=168)] = 24

class ShareOut(BaseModel):
    id: UUID
    url: str
    expires_at: datetime

class ShareStatus(BaseModel):
    id: UUID
    expires_at: datetime
    revoked_at: datetime | None
    created_at: datetime

class PublicLetter(BaseModel):
    format: Format
    body: str
    media_url: str | None
    expires_at: datetime

class RestIn(Input):
    client_id: UUID
    local_date: date
    duration_seconds: Annotated[int, Field(ge=1,le=300)]

class RestOut(RestIn):
    id: UUID
    created_at: datetime

class RecordSummary(BaseModel):
    id: UUID
    kind: Literal["mood","conversation","practice","letter","rest"]
    local_date: date
    title: str
    mood: Mood | None = None
    topic: Topic | None = None
    format: Format | None = None
    created_at: datetime

class RecordsOut(BaseModel):
    records: list[RecordSummary]
    limit: int
    offset: int

class DeleteAccountIn(Input):
    confirm_delete: Literal[True]
