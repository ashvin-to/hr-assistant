"""POST /chat — authenticated, CSRF-guarded, rate-limited chat endpoint.

Identity comes exclusively from the JWT-cookie session dependency; the
request schema has no employee field. Provider failures and DB errors are
handled inside the orchestrator as safe structured responses (no stack
traces or internal details to clients).
"""

import uuid

from fastapi import APIRouter, Depends, HTTPException, Request, Response, status
from sqlalchemy.orm import Session

from app.csrf import require_trusted_origin
from app.db import get_db
from app.llm.factory import get_llm_provider_or_none
from app.models import Employee
from app.rate_limit import RateLimiter
from app.schemas import ChatRequest, ChatResponse
from app.security import get_current_employee
from app.services.chat import ChatOrchestrator

router = APIRouter(tags=["chat"])


def get_rate_limiter(request: Request) -> RateLimiter:
    return request.app.state.rate_limiter


@router.post("/chat", response_model=ChatResponse)
async def chat(
    payload: ChatRequest,
    request: Request,
    response: Response,
    db: Session = Depends(get_db),
    employee: Employee = Depends(get_current_employee),
    provider=Depends(get_llm_provider_or_none),
    rate_limiter: RateLimiter = Depends(get_rate_limiter),
) -> ChatResponse:
    require_trusted_origin(request)

    retry_after = rate_limiter.check(employee.id)
    if retry_after is not None:
        raise HTTPException(
            status_code=status.HTTP_429_TOO_MANY_REQUESTS,
            detail="Too many requests. Please wait a moment and try again.",
            headers={"Retry-After": str(int(retry_after) + 1)},
        )

    request_id = uuid.uuid4().hex
    response.headers["X-Request-ID"] = request_id
    orchestrator = ChatOrchestrator(db, employee, provider, request_id)
    return await orchestrator.handle(payload.message)
