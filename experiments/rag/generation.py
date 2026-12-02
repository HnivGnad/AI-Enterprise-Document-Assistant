"""Run the frozen extractive QA and summary rubric against real local Ollama."""

import argparse
import json
import os
from dataclasses import asdict
from hashlib import sha256
from http.client import HTTPConnection
from pathlib import Path
from statistics import mean
from time import perf_counter

import torch

from app.ai.embeddings.minilm import MiniLMEmbedder
from app.ai.rag.ollama import OllamaConfig, OllamaGenerator
from app.schemas.chat import ChatRequest
from app.schemas.summarize import SummaryRequest
from app.services.chat import (
    BASELINE_CONTEXT,
    COMPACT_CONTEXT,
    MIN_CHUNK_SCORE,
    MIN_SPAN_SCORE,
    ChatService,
)
from app.services.summarize import SummaryService
from experiments.rag.lab import indexed_lab
from experiments.rag.pilot import PILOT_PATH, load_pilot
from experiments.rag.retrieval import percentile

MODEL = "qwen2.5:0.5b-instruct-q4_K_M"
MODEL_DIGEST = "a8b0c51577010a279d933d14c2a8ab4b268079d44c5c8830c0a93900f1827c67"


class RecordedProvider:
    def __init__(self, provider):
        self.provider = provider
        self.calls = []

    def generate(self, prompt, *, system_prompt=None):
        started = perf_counter()
        selected = self.provider.generate(prompt, system_prompt=system_prompt)
        self.calls.append(
            {
                "evidence": [item["text"] for item in json.loads(prompt)["evidence"]],
                "prompt_bytes": len(prompt.encode("utf-8")),
                "generation_ms": round((perf_counter() - started) * 1000, 3),
                "selection": selected,
            }
        )
        return selected


def _evaluate(lab, originals, references, text, response, calls, elapsed):
    gold = {(span.document_id, span.locator, span.quote) for span in references}
    cited = {
        (
            lab.documents[item.document_id],
            item.locator.reference if item.locator else None,
            item.excerpt,
        )
        for item in response.citations
    }
    expected_text = {span.quote for span in references}
    sent = [span for call in calls for span in call["evidence"]]
    covered = gold & cited
    supported = sum(
        quote in originals.get((doc, locator), "") for doc, locator, quote in cited
    )
    literal = text == " ".join(item.excerpt for item in response.citations)
    return {
        "answer": text,
        "answerable": bool(gold),
        "reference_precision": len(covered) / len(cited) if cited else None,
        "abstained": response.abstained,
        "complete": (bool(gold) and gold <= cited and not response.abstained)
        or (not gold and response.abstained),
        "reference_span_coverage": len(covered) / len(gold) if gold else None,
        "citation_support": supported / len(cited) if cited else None,
        "literal_answer": literal if cited else None,
        "context_precision": sum(span in expected_text for span in sent) / len(sent)
        if sent
        else None,
        "context_recall": len(set(sent) & expected_text) / len(expected_text)
        if expected_text
        else None,
        "citations": sorted(
            [
                {"document": doc, "locator": locator, "excerpt": quote}
                for doc, locator, quote in cited
            ],
            key=lambda item: (item["document"], item["locator"] or "", item["excerpt"]),
        ),
        "calls": calls,
        "prompt_bytes": sum(call["prompt_bytes"] for call in calls),
        "generation_ms": round(sum(call["generation_ms"] for call in calls), 3),
        "elapsed_ms": round(elapsed, 3),
    }


def _aggregate(rows):
    keys = (
        "reference_precision",
        "reference_span_coverage",
        "citation_support",
        "context_precision",
        "context_recall",
    )
    answered = [row for row in rows if not row["abstained"]]
    return {
        "complete": sum(row["complete"] for row in rows),
        "cases": len(rows),
        "abstained": len(rows) - len(answered),
        "correct_abstentions": sum(
            not row["answerable"] and row["abstained"] for row in rows
        ),
        "unanswerable_cases": sum(not row["answerable"] for row in rows),
        "literal_answers": sum(bool(row["literal_answer"]) for row in answered),
        **{
            key: round(mean(values), 4)
            if (values := [row[key] for row in rows if row[key] is not None])
            else None
            for key in keys
        },
        "total_prompt_bytes": sum(row["prompt_bytes"] for row in rows),
        "p50_ms": percentile([row["elapsed_ms"] for row in rows], 0.50),
        "p95_ms": percentile([row["elapsed_ms"] for row in rows], 0.95),
        "generation_p95_ms": percentile(
            [row["generation_ms"] for row in rows if row["calls"]], 0.95
        )
        if any(row["calls"] for row in rows)
        else None,
    }


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--split", choices=["dev", "held_out"], required=True)
    parser.add_argument("--output", type=Path, required=True)
    args = parser.parse_args()
    torch.set_num_threads(2)
    pilot = load_pilot()
    cases = [case for case in pilot.cases if case.split == args.split]
    originals = {
        (doc.id, section.locator): section.text
        for doc in pilot.documents
        for section in doc.sections
    }
    embedder = MiniLMEmbedder(local_files_only=True)
    url = os.getenv("RAG_EVAL_OLLAMA_URL", "http://127.0.0.1:11443")
    if url not in {"http://127.0.0.1:11443", "http://127.0.0.1:11445"}:
        raise ValueError("Evaluation requires the RAG or Integration loopback fixture")
    connection = HTTPConnection("127.0.0.1", int(url.rsplit(":", 1)[1]), timeout=5)
    try:
        connection.request("GET", "/api/tags")
        response = connection.getresponse()
        if response.status != 200 or not any(
            item["name"] == MODEL and item["digest"] == MODEL_DIGEST
            for item in json.loads(response.read(1024 * 1024))["models"]
        ):
            raise RuntimeError("Pinned evaluation model is missing or mismatched")
    finally:
        connection.close()
    provider = OllamaGenerator(OllamaConfig(url, MODEL, max_output_tokens=32))
    provider.generate("Return only the word READY.")
    report = {
        "dataset": pilot.version,
        "dataset_sha256": sha256(
            PILOT_PATH.read_text(encoding="utf-8").encode("utf-8")
        ).hexdigest(),
        "contexts": {
            "baseline": asdict(BASELINE_CONTEXT),
            "compact": asdict(COMPACT_CONTEXT),
        },
        "retrieval": {
            "method": "semantic",
            "chunk_cosine_floor": MIN_CHUNK_SCORE,
            "span_cosine_floor": MIN_SPAN_SCORE,
        },
        "split": args.split,
        "chunk_variant": "CH-02",
        "embedding_revision": embedder.model_revision,
        "ollama_model": MODEL,
        "ollama_model_digest": MODEL_DIGEST,
        "qa": {},
        "summary": {},
    }

    with indexed_lab(pilot, "CH-02", embedder) as lab:
        # Alternate which policy goes first to reduce systematic warm-state bias.
        cases_by_policy = {"baseline": [], "compact": []}
        policies = {"baseline": BASELINE_CONTEXT, "compact": COMPACT_CONTEXT}
        for index, case in enumerate(cases):
            for name in (
                ("baseline", "compact") if index % 2 == 0 else ("compact", "baseline")
            ):
                recorder = RecordedProvider(provider)
                service = ChatService(
                    lab.search, recorder, lambda: embedder, policies[name]
                )
                started = perf_counter()
                result = service.answer(
                    ChatRequest(question=case.question, filters=lab.filters)
                )
                elapsed = (perf_counter() - started) * 1000
                row = _evaluate(
                    lab,
                    originals,
                    case.evidence,
                    result.answer,
                    result,
                    recorder.calls,
                    elapsed,
                )
                cases_by_policy[name].append({"id": case.id, "kind": case.kind, **row})
        for name, rows in cases_by_policy.items():
            report["qa"][name] = {"metrics": _aggregate(rows), "cases": rows}
            print(name, report["qa"][name]["metrics"], flush=True)

        summary_rows = []
        for document_id, slug in lab.documents.items():
            references = [
                case.evidence[0]
                for case in cases
                if len(case.evidence) == 1 and case.evidence[0].document_id == slug
            ]
            if not references:
                continue
            recorder = RecordedProvider(provider)
            started = perf_counter()
            response = SummaryService(lab.search, recorder).summarize(
                SummaryRequest(document_id=document_id)
            )
            elapsed = (perf_counter() - started) * 1000
            row = _evaluate(
                lab,
                originals,
                references,
                response.summary,
                response,
                recorder.calls,
                elapsed,
            )
            summary_rows.append({"id": slug, **row})
        report["summary"] = {"metrics": _aggregate(summary_rows), "cases": summary_rows}
        print("summary", report["summary"]["metrics"], flush=True)
    args.output.write_text(json.dumps(report, indent=2) + "\n", encoding="utf-8")


if __name__ == "__main__":
    main()
