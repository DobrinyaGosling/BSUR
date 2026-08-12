from fastapi import APIRouter
from pydantic import BaseModel, Field

from src.db.mongo import MongoWordRepository
from src.parser.search_synonyms import get_synonyms_batch


router = APIRouter(prefix="/api", tags=["synonyms"])


class WordsRequest(BaseModel):
    words: list[str] = Field(default_factory=list)
    limit: int = 2


@router.post("/synonyms")
async def create_synonyms(payload: WordsRequest):
    words = [w.strip() for w in payload.words if isinstance(w, str) and w.strip()]
    if not words:
        return {}

    limit = payload.limit if payload.limit > 0 else 2
    synonyms_map = await get_synonyms_batch(words, limit=limit)

    repo = MongoWordRepository()

    result = {}
    for word, synonyms in synonyms_map.items():
        synonyms = synonyms or []
        repo.set_synonyms(word, synonyms)
        result[word] = tuple(synonyms)

    return result
