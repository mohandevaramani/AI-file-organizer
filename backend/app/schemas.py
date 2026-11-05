from pydantic import BaseModel, Field
from typing import Literal

class PreviewRequest(BaseModel):
    source: str
    mode: Literal["type", "ai"] = "ai"
    smart_rename: bool = True
    auto_folders: bool = True
    detect_duplicates: bool = True
    excluded_extensions: list[str] = Field(default_factory=list)

class ApplyRequest(BaseModel):
    preview_id: str
    confirm: bool = False

class UndoRequest(BaseModel):
    session_id: str
