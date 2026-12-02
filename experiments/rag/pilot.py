"""Read and validate the versioned synthetic RAG pilot."""

from collections import Counter
from pathlib import Path
from typing import Literal

from pydantic import BaseModel, Field, model_validator

PILOT_PATH = Path(__file__).resolve().parents[2] / "data/evaluation/rag_pilot_v1.json"
Split = Literal["dev", "held_out"]


class Section(BaseModel):
    locator: str
    text: str = Field(min_length=1)


class Original(BaseModel):
    id: str
    split: Split
    filename: str
    sections: list[Section] = Field(min_length=1)


class Evidence(BaseModel):
    document_id: str
    locator: str
    start: int = Field(ge=0)
    end: int = Field(gt=0)
    quote: str = Field(min_length=1)


class Case(BaseModel):
    id: str
    split: Split
    kind: Literal[
        "single", "paraphrase", "multi", "unanswerable", "embedded_instruction"
    ]
    question: str = Field(min_length=1)
    reference_answer: str | None
    evidence: list[Evidence]
    parts: list[str] | None = None


class Pilot(BaseModel):
    version: Literal["rag-pilot-v1"]
    provenance: str
    documents: list[Original]
    cases: list[Case] = Field(min_length=30, max_length=50)

    @model_validator(mode="after")
    def validate_annotations(self) -> "Pilot":
        originals = {doc.id: doc for doc in self.documents}
        if len(originals) != len(self.documents) or len(
            {c.id for c in self.cases}
        ) != len(self.cases):
            raise ValueError("Duplicate document or case ID")
        if len({case.question.casefold() for case in self.cases}) != len(self.cases):
            raise ValueError("Duplicate question")
        sections = {
            (doc.id, section.locator): section.text
            for doc in self.documents
            for section in doc.sections
        }
        if len(sections) != sum(len(doc.sections) for doc in self.documents):
            raise ValueError("Duplicate source locator")

        for case in self.cases:
            if case.kind == "unanswerable":
                if case.reference_answer is not None or case.evidence or case.parts:
                    raise ValueError(
                        f"Unanswerable case has a reference answer: {case.id}"
                    )
                continue
            distinct_docs = {span.document_id for span in case.evidence}
            if case.kind == "multi":
                if len(distinct_docs) < 2 or len(case.parts or []) != len(
                    case.evidence
                ):
                    raise ValueError(
                        f"Missing multi-document evidence or parts: {case.id}"
                    )
            elif len(case.evidence) != 1 or case.parts:
                raise ValueError(f"Expected one source span: {case.id}")
            if case.reference_answer != " ".join(span.quote for span in case.evidence):
                raise ValueError(
                    f"Reference answer differs from its evidence: {case.id}"
                )
            for span in case.evidence:
                original = originals.get(span.document_id)
                source = sections.get((span.document_id, span.locator))
                if original is None or original.split != case.split or source is None:
                    raise ValueError(
                        f"Unrecognized source or evidence across splits: {case.id}"
                    )
                if (
                    not span.start < span.end <= len(source)
                    or source[span.start : span.end] != span.quote
                ):
                    raise ValueError(
                        f"Incorrect original-document evidence offsets: {case.id}"
                    )

        required = {"paraphrase", "multi", "unanswerable", "embedded_instruction"}
        for split in ("dev", "held_out"):
            if not required <= {
                case.kind for case in self.cases if case.split == split
            }:
                raise ValueError(f"Missing case types for {split}")
        return self


def load_pilot(path: Path = PILOT_PATH) -> Pilot:
    return Pilot.model_validate_json(path.read_text(encoding="utf-8"))


if __name__ == "__main__":
    pilot = load_pilot()
    print(pilot.version, len(pilot.documents), len(pilot.cases))
    for split in ("dev", "held_out"):
        print(
            split,
            dict(Counter(case.kind for case in pilot.cases if case.split == split)),
        )
