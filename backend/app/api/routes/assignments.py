from fastapi import APIRouter, status

from app.db.session import DbSession
from app.schemas.assignment import AssignmentCreate, AssignmentRead
from app.services.assignment_service import AssignmentService

router = APIRouter(prefix="/assignments", tags=["assignments"])


@router.post("", response_model=AssignmentRead, status_code=status.HTTP_201_CREATED)
def create_assignment(payload: AssignmentCreate, db: DbSession) -> AssignmentRead:
    return AssignmentService(db).create_assignment(payload)
