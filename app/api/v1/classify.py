from fastapi import APIRouter, HTTPException

from app.core.classifier import classify_text
from app.schemas.classify import ClassificationRequest, ClassificationResponse
from app.schemas.documents import DocumentErrorResponse
from ml.inference.classifier import ClassifierUnavailable, InvalidClassifierInput

router = APIRouter(prefix="/api/v1/classify", tags=["classification"])


@router.post(
    "",
    response_model=ClassificationResponse,
    responses={
        422: {"model": DocumentErrorResponse},
        503: {"model": DocumentErrorResponse},
    },
)
def classify(request: ClassificationRequest) -> ClassificationResponse:
    try:
        result = classify_text(request.text)
    except InvalidClassifierInput:
        raise HTTPException(422, "Document text is empty") from None
    except ClassifierUnavailable:
        raise HTTPException(503, "Classification service unavailable") from None
    return ClassificationResponse.model_validate(result)
