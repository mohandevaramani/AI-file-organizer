from pydantic import BaseModel, Field
from typing import Literal, Optional, List, Dict, Any

class PreviewRequest(BaseModel):
    source: str
    destination: Optional[str] = None
    mode: Literal["subject", "autodiscover", "type", "ai"] = "subject"
    selected_subjects: Optional[List[str]] = None
    smart_rename: bool = False
    detect_duplicates: bool = True
    excluded_extensions: List[str] = Field(default_factory=list)
    custom_clusters: Optional[List[Dict[str, Any]]] = None

class FileOverride(BaseModel):
    relative_path: str
    target_folder: Optional[str] = None
    new_name: Optional[str] = None
    category: Optional[str] = None
    subcategory: Optional[str] = None
    excluded: bool = False

class ApplyRequest(BaseModel):
    preview_id: str
    confirm: bool = True
    overrides: Optional[List[FileOverride]] = None

class UndoRequest(BaseModel):
    session_id: str

class SubjectCreate(BaseModel):
    name: str
    subcategories: List[str] = Field(default_factory=list)

class SubjectUpdate(BaseModel):
    name: str
    subcategories: List[str] = Field(default_factory=list)
    is_active: bool = True

class SubcategoryAdd(BaseModel):
    subcategory: str

class SubcategoryRename(BaseModel):
    old_name: str
    new_name: str

class SettingsUpdate(BaseModel):
    ollama_url: Optional[str] = None
    ollama_model: Optional[str] = None
    default_source: Optional[str] = None
    default_destination: Optional[str] = None
    theme: Optional[str] = None
    smart_rename: Optional[str] = None
    auto_confirm: Optional[str] = None
