from typing import Literal, Optional
from pydantic import BaseModel, EmailStr

class RegisterRequest(BaseModel):
    full_name: str
    email: EmailStr
    phone: str
    password: str
    role: Literal["student", "parent", "teacher"]
    # Role-specific optional fields
    roll_number: Optional[str] = None
    occupation: Optional[str] = None
    employee_id: Optional[str] = None
    department: Optional[str] = None
    # Optional parent-student link during parent registration
    student_roll_number: Optional[str] = None
    relationship: Optional[str] = "Parent"


class LoginRequest(BaseModel):
    email: EmailStr
    password: str