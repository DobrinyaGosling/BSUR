from pymongo import MongoClient
from src.settings import settings


class MongoWordRepository:
    def __init__(self):

        self.client = MongoClient(settings.mongo_db_url)
        self.db = self.client[settings.MONGO_DB_NAME]
        self.synonym_collection = self.db["synonym_word"]

    def set_synonyms(self, word: str, synonyms: list[str]) -> None:
        self.synonym_collection.update_one(
            {"word": word},
            {"$set": {"word": word, "synonyms": synonyms}},
            upsert=True,
        )

    def get_synonyms(self, word: str) -> list[str]:
        doc = self.synonym_collection.find_one({"word": word})
        if not doc:
            return []
        return doc.get("synonyms", [])
