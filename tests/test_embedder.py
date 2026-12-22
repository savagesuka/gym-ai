import numpy as np
import pytest

from gym_ai.retrieval.embedder import Embedder


@pytest.mark.slow
def test_real_e5_small_embedder(tmp_path):
    pytest.importorskip("sentence_transformers")
    emb = Embedder("intfloat/multilingual-e5-small", cache_dir=tmp_path)
    q = emb.encode_query("жим лёжа")
    assert q.shape == (384,)
    assert np.linalg.norm(q) == pytest.approx(1.0, abs=1e-4)
    docs = emb.encode_documents(["жим штанги лёжа", "бег на дорожке"])
    assert docs.shape == (2, 384)
    norms = np.linalg.norm(docs, axis=1)
    assert np.allclose(norms, 1.0, atol=1e-4)
    assert float(docs[0] @ q) > float(docs[1] @ q)
    # кэш: повторное кодирование не меняет результат
    again = emb.encode_documents(["жим штанги лёжа", "бег на дорожке"])
    assert np.allclose(docs, again)
    assert list(tmp_path.rglob("*.npy"))
