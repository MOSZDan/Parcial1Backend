from datetime import datetime
from pydantic import BaseModel


class RealtimeEvent(BaseModel):
    type: str
    message: str
    created_at: datetime
