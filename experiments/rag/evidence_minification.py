"""Compare evidence JSON formats over the same development QA and summary cases."""

import argparse
import json
import platform
from contextlib import contextmanager, nullcontext
from hashlib import sha256
from http.client import HTTPConnection
from pathlib import Path
from time import perf_counter
from unittest.mock import patch

import torch

from app.ai.embeddings.minilm import MiniLMEmbedder
from app.ai.rag import evidence
from app.ai.rag.ollama import OllamaConfig, OllamaGenerator
from app.schemas.chat import ChatRequest
from app.schemas.summarize import SummaryRequest
from app.services.chat import ChatService
from app.services.summarize import SummaryService
from experiments.rag.generation import (
    MODEL,
    MODEL_DIGEST,
    RecordedProvider,
    _aggregate,
    _evaluate,
)
from experiments.rag.lab import indexed_lab
from experiments.rag.pilot import PILOT_PATH, load_pilot


class PairedRecorder(RecordedProvider):
    def __init__(self, provider):
        super().__init__(provider)
        self.prompts = []

    def generate(self, prompt, *, system_prompt=None):
        self.prompts.append((json.loads(prompt), system_prompt))
        return super().generate(prompt, system_prompt=system_prompt)


def _compact_assembly(question, spans, **kwargs):
    prompt, selected = evidence.assemble_evidence(question, spans, **kwargs)
    return json.dumps(
        json.loads(prompt), ensure_ascii=False, separators=(",", ":")
    ), selected


@contextmanager
def _trial_serializer():
    # Keep the production serializer and its byte budget. Change only the emitted prompt.
    with (
        patch("app.services.chat.assemble_evidence", _compact_assembly),
        patch("app.services.summarize.assemble_evidence", _compact_assembly),
    ):
        yield


def _ollama_version() -> str:
    connection = HTTPConnection("127.0.0.1", 11443, timeout=5)
    try:
        connection.request("GET", "/api/tags")
        response = connection.getresponse()
        if response.status != 200 or not any(
            model["name"] == MODEL and model["digest"] == MODEL_DIGEST
            for model in json.loads(response.read(1024 * 1024))["models"]
        ):
            raise RuntimeError("Pinned RAG Ollama model is missing or mismatched")
        connection.request("GET", "/api/version")
        return json.loads(connection.getresponse().read(1024))["version"]
    finally:
        connection.close()


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--output", type=Path, required=True)
    args = parser.parse_args()
    torch.set_num_threads(2)
    pilot = load_pilot()
    cases = [case for case in pilot.cases if case.split == "dev"]
    originals = {
        (doc.id, section.locator): section.text
        for doc in pilot.documents
        for section in doc.sections
    }
    embedder = MiniLMEmbedder(local_files_only=True)
    embedder.encode(["Warm the pinned evaluation model."])
    ollama_version = _ollama_version()
    provider = OllamaGenerator(
        OllamaConfig("http://127.0.0.1:11443", MODEL, max_output_tokens=32)
    )
    provider.generate("Return only the word READY.")

    report = {
        "dataset": pilot.version,
        "dataset_sha256": sha256(
            PILOT_PATH.read_text(encoding="utf-8").encode("utf-8")
        ).hexdigest(),
        "split": "dev",
        "chunk_variant": "CH-01",
        "embedding_revision": embedder.model_revision,
        "platform": platform.platform(),
        "torch": str(torch.__version__),
        "embedding_threads": torch.get_num_threads(),
        "ollama_version": ollama_version,
        "ollama_model": MODEL,
        "ollama_model_digest": MODEL_DIGEST,
        "cases": [],
    }
    with indexed_lab(pilot, "CH-01", embedder) as lab:
        jobs = [("qa", case.id, case.question, case.evidence) for case in cases]
        for document_id, slug in lab.documents.items():
            reference = [
                case.evidence[0]
                for case in cases
                if len(case.evidence) == 1 and case.evidence[0].document_id == slug
            ]
            if reference:
                jobs.append(("summary", slug, document_id, reference))

        for index, (task, case_id, request, reference) in enumerate(jobs):
            paired = {}
            order = (
                ("baseline", "minified") if index % 2 == 0 else ("minified", "baseline")
            )
            for mode in order:
                recorder = PairedRecorder(provider)
                serializer = (
                    _trial_serializer() if mode == "minified" else nullcontext()
                )
                with serializer:
                    started = perf_counter()
                    if task == "qa":
                        response = ChatService(
                            lab.search, recorder, lambda: embedder
                        ).answer(ChatRequest(question=request, filters=lab.filters))
                        text = response.answer
                    else:
                        response = SummaryService(lab.search, recorder).summarize(
                            SummaryRequest(document_id=request)
                        )
                        text = response.summary
                    elapsed = (perf_counter() - started) * 1000
                rubric = _evaluate(
                    lab, originals, reference, text, response, recorder.calls, elapsed
                )
                paired[mode] = (
                    recorder.prompts,
                    response.model_dump(exclude={"latency_ms"}),
                    rubric,
                )

            baseline, candidate = paired["baseline"], paired["minified"]
            report["cases"].append(
                {
                    "id": case_id,
                    "task": task,
                    "order": order,
                    "same_prompt_contents": baseline[0] == candidate[0],
                    "same_response": baseline[1] == candidate[1],
                    "baseline": baseline[2],
                    "minified": candidate[2],
                }
            )

    report["metrics"] = {
        task: {
            mode: _aggregate(
                [case[mode] for case in report["cases"] if case["task"] == task]
            )
            for mode in ("baseline", "minified")
        }
        for task in ("qa", "summary")
    }
    report["equivalent_cases"] = sum(
        case["same_prompt_contents"] and case["same_response"]
        for case in report["cases"]
    )
    args.output.write_text(json.dumps(report, indent=2) + "\n", encoding="utf-8")
    print(json.dumps(report["metrics"], indent=2), flush=True)
    print(
        f"Exact prompt and response equivalence: {report['equivalent_cases']}/{len(jobs)}"
    )
    if report["equivalent_cases"] != len(jobs):
        raise SystemExit("Minification changed prompt contents or responses")


if __name__ == "__main__":
    main()
