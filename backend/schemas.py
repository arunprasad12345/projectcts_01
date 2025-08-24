from pydantic import BaseModel, EmailStr, constr
from typing import Optional, List

class SignupRequest(BaseModel):
    email: EmailStr
    username: constr(min_length=3, max_length=50)
    password: constr(min_length=8, max_length=128)

class LoginRequest(BaseModel):
    username: str
    password: str

class TokenResponse(BaseModel):
    access_token: str
    token_type: str = "bearer"

class ChatStartRequest(BaseModel):
    disease: str

class ChatContextInput(BaseModel):
    age: int
    days_since_onset: int

class ChatMessageRequest(BaseModel):
    message: str

class Citation(BaseModel):
    doc_title: str
    page: int

class ChatResponse(BaseModel):
    reply: str
    citations: List[Citation]
