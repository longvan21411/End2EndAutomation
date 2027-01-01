import hashlib
import tarfile
from functools import lru_cache
from pathlib import Path
from tempfile import TemporaryDirectory
from threading import Lock

import httpx2 as httpx

from observability import ai

from ..storage import meter
from .ingest import ModelUnavailable, Unavailable

MODEL_NAME = "all-MiniLM-L6-v2"
MODEL_URL = f"https://chroma-onnx-models.s3.amazonaws.com/{MODEL_NAME}/onnx.tar.gz"
SHA256 = "913d7300ceae3b2dbc2c50d1de4baacab4be7b9380491c27fab7418616a16ec3"
_model_lock = Lock()


def verified(path):
    with path.open("rb") as stream:
        return hashlib.file_digest(stream, "sha256").hexdigest() == SHA256


def archive_path():
    return Path.home() / ".cache" / "chroma" / "onnx_models" / MODEL_NAME / "onnx.tar.gz"


def archive():
    # Reuse the notebook cache. Publish only a completely verified download.
    path = archive_path()
    if not path.exists():
        path.parent.mkdir(parents=True, exist_ok=True)
        with TemporaryDirectory(dir=path.parent) as work:
            tmp = Path(work) / "download"
            with httpx.stream("GET", MODEL_URL, timeout=60) as response, tmp.open("wb") as dest:
                response.raise_for_status()
                for block in response.iter_bytes():
                    dest.write(block)
            if not verified(tmp):
                raise Unavailable
            tmp.replace(path)
    if not verified(path):
        raise Unavailable
    return path


@lru_cache(maxsize=1)
def model():
    import onnxruntime as ort
    from tokenizers import Tokenizer

    with tarfile.open(archive(), "r:gz") as bundle:
        tokenizer = Tokenizer.from_buffer(bundle.extractfile("onnx/tokenizer.json").read())
        tokenizer.enable_truncation(max_length=256)
        tokenizer.enable_padding()
        options = ort.SessionOptions()
        options.intra_op_num_threads = 2
        session = ort.InferenceSession(
            bundle.extractfile("onnx/model.onnx").read(),
            sess_options=options,
            providers=["CPUExecutionProvider"],
        )
    return tokenizer, session


def embed(texts):
    return embed_with_usage(texts)[0]


def embed_with_usage(texts):
    with meter.measure("MiniLM", MODEL_NAME) as usage:
        vectors, count = _embed(texts)
        usage.update(input_tokens=count, output_tokens=0, total_tokens=count)
        return vectors, count


def _embed(texts):
    import numpy as np

    try:
        with _model_lock:
            tokenizer, session = model()
        tokens = tokenizer.encode_batch(texts)
        masks = np.asarray([t.attention_mask for t in tokens], dtype=np.int64)
        inputs = {
            "input_ids": np.asarray([t.ids for t in tokens], dtype=np.int64),
            "attention_mask": masks,
            "token_type_ids": np.zeros_like(masks),
        }
        # Mean pool non-padding tokens and normalize each passage to unit length.
        states = session.run(None, inputs)[0]
        pooled = (states * masks[:, :, None]).sum(axis=1) / masks.sum(axis=1, keepdims=True)
        vectors = (pooled / np.linalg.norm(pooled, axis=1, keepdims=True)).tolist()
        return vectors, int(masks.sum())
    except Exception as exc:
        raise ModelUnavailable from exc


class Chroma:
    """Chroma v2 HTTP with bounded requests and explicit local embeddings."""

    def __init__(self, options, scope):
        self.base = (
            f"http://{options.host}:{options.port}/api/v2/tenants/default_tenant/"
            "databases/default_database/collections"
        )
        self.name = f"bmf_{scope}"

    @ai.observed("chroma")
    def post(self, path, **body):
        try:
            response = httpx.post(self.base + path, json=body, timeout=15, trust_env=False)
            response.raise_for_status()
            return response.json() if response.content else None
        except (httpx.HTTPError, ValueError) as exc:
            raise Unavailable from exc

    def collection(self):
        return "/" + self.post("", name=self.name, get_or_create=True)["id"]

    def write(self, key, rows):
        path = self.collection()
        total_tokens = 0
        for offset in range(0, len(rows), 32):
            batch = rows[offset : offset + 32]
            ids = [r[0] for r in batch]
            vectors, tokens = embed_with_usage([r[1] for r in batch])
            total_tokens += tokens
            self.post(
                path + "/upsert",
                ids=ids,
                embeddings=vectors,
                metadatas=[{"revision_key": key} for _ in ids],
            )
            if set(self.post(path + "/get", ids=ids, include=[])["ids"]) != set(ids):
                raise Unavailable

        return total_tokens

    def remove(self, key):
        self.post(self.collection() + "/delete", where={"revision_key": key})

    def query(self, keys, vector, k):
        reply = self.post(
            self.collection() + "/query",
            query_embeddings=[vector],
            n_results=k,
            where={"revision_key": {"$in": keys}},
            include=["distances"],
        )
        return zip(reply["ids"][0], reply["distances"][0], strict=True)
