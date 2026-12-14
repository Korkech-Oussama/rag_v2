from pydantic import BaseModel, Field, ConfigDict
from typing import List
import uuid


class MinimalSource(BaseModel):
	file_path: str
	first_character_index: int
	last_character_index: int
	score: float | None = None


class UnansweredQuestion(BaseModel):
	question_id: str = Field(default_factory=lambda:
	str(uuid.uuid4()))
	question: str


class AnsweredQuestion(UnansweredQuestion):
	sources: List[MinimalSource]
	answer: str



class RagDataset(BaseModel):
	rag_questions: List[AnsweredQuestion | UnansweredQuestion]


class MinimalSearchResults(BaseModel):
	question_id: str
	question: str
	retrieved_sources: List[MinimalSource]


class MinimalAnswer(MinimalSearchResults):
	answer: str


class StudentSearchResults(BaseModel):
	search_results: List[MinimalSearchResults]
	k: int


class StudentSearchResultsAndAnswer(BaseModel):
	search_results: List[MinimalAnswer]
	k: int


class FileRecord(BaseModel):
	file_hash: str
	chunk_ids: list[int] = Field(default_factory=list)

class Manifest(BaseModel):

	model_config = ConfigDict(extra='forbid')
	max_chunk_size: int = Field(gt=0, le=2000)
	version: int = 0
	files: dict[str, FileRecord] = Field(default_factory=dict)
