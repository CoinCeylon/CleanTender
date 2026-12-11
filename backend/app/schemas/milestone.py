from pydantic import BaseModel, ConfigDict

from app.schemas.common import Hex64


class ReleasedRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")
    release_tx: Hex64
