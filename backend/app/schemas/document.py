from datetime import datetime

from pydantic import BaseModel, ConfigDict


class DocumentOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    tender_id: int
    filename: str
    content_type: str
    size_bytes: int
    sha256: str
    created_at: datetime
