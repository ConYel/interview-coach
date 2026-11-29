# Copyright 2026 Konstantinos Geles
# SPDX-License-Identifier: Apache-2.0
import hashlib
import json
import math
import os
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from threading import Lock

import torch
from pydantic import BaseModel, ConfigDict, Field
from transformers import AutoModelForSequenceClassification, AutoTokenizer

ROOT = Path(os.environ.get("REWARD_MODEL_DIR", "/srv/reward-model"))
WEIGHTS_SHA256 = "3d69b6b2547da609fabfe9fe21bf7f860bf7ceb5e0bb0a06fcf45005b7076988"
MAX_BODY = 40_000
MAX_TOKENS = 2048


class _Request(BaseModel, frozen=True):
    model_config = ConfigDict(extra="forbid")
    job_posting: str = Field(min_length=1, max_length=20_000, strict=True)
    question: str = Field(min_length=1, max_length=2_000, strict=True)
    answer: str = Field(min_length=1, max_length=12_000, strict=True)


with (ROOT / "model.safetensors").open("rb") as weights:
    if hashlib.file_digest(weights, "sha256").hexdigest() != WEIGHTS_SHA256:
        raise SystemExit("model checksum mismatch")
torch.set_num_threads(4)
_MODEL = AutoModelForSequenceClassification.from_pretrained(
    ROOT,
    local_files_only=True,
    trust_remote_code=False,
    use_safetensors=True,
    dtype=torch.float32,
    attn_implementation="eager",
    num_labels=1,
).eval()
_TOKENIZER = AutoTokenizer.from_pretrained(ROOT, local_files_only=True)
_LOCK = Lock()


def _reward(request: _Request) -> float:
    prompt = (
        f"Job posting:\n{request.job_posting[:4000]}\n\nInterview question: "
        f"{request.question}"
    )
    text = _TOKENIZER.apply_chat_template(
        [
            {"role": "user", "content": prompt},
            {"role": "assistant", "content": request.answer},
        ],
        tokenize=False,
    )
    if _TOKENIZER.bos_token and text.startswith(_TOKENIZER.bos_token):
        text = text[len(_TOKENIZER.bos_token) :]
    inputs = _TOKENIZER(text, return_tensors="pt", truncation=False)
    if inputs["input_ids"].shape[1] > MAX_TOKENS:
        raise ValueError("too long")
    with _LOCK, torch.inference_mode():
        reward = float(_MODEL(**inputs).logits[0][0])
    if not math.isfinite(reward):
        raise ValueError("nonfinite")
    return reward


class _Handler(BaseHTTPRequestHandler):
    def _send(self, status: int, body: dict[str, object]) -> None:
        data = json.dumps(body).encode()
        self.send_response(status)
        self.send_header("Content-Type", "application/json")
        self.send_header("Content-Length", str(len(data)))
        self.end_headers()
        self.wfile.write(data)

    def do_GET(self) -> None:
        if self.path != "/health":
            self._send(404, {"error": "not found"})
            return
        self._send(200, {"ready": True})

    def do_POST(self) -> None:
        length = int(self.headers.get("Content-Length", "0") or 0)
        if self.path != "/score" or not 0 < length <= MAX_BODY:
            self._send(400, {"error": "bad request"})
            return
        try:
            request = _Request.model_validate_json(self.rfile.read(length))
            reward = _reward(request)
        except ValueError:
            self._send(422, {"error": "invalid input"})
            return
        self._send(200, {"reward": reward})

    def log_message(self, format: str, *args: object) -> None:
        return


ThreadingHTTPServer(("127.0.0.1", 8090), _Handler).serve_forever()
