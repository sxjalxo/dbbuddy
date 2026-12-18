"""Guards the chromadb/tokenizers API contract the embedding path depends on.

Why this file exists, specifically.

On 2026-12-15 ``tokenizers`` 1.0.0 replaced ``Tokenizer.enable_truncation()`` and
``Tokenizer.enable_padding()`` with ``truncation``/``padding`` properties.
chromadb's ``ONNXMiniLM_L6_V2`` — the embedding function
``dbbuddy_core.vector_store`` holds process-wide — still calls the removed
methods, and declares ``tokenizers>=0.13.2`` with no upper bound. So a fresh
resolve took 1.0.0 and every embedding write started raising ``AttributeError``.

Three things made that worse than it needed to be:

* It broke *writes*, not a scan. The nightly dogfood suites went from green to 39
  EXECUTES findings per dataset on an unchanged tree.
* Nothing could route around it. The failure is at call time rather than
  construction, so the ``try``/``except`` in ``get_embedding_function()`` never
  sees it, and Chroma's own default is the same class — there is nothing to fall
  back to.
* Nothing caught the release for three nights. Not for want of coverage —
  ``tests/test_engine_performance_paths.py::TestQueryResponsePayload`` exercises
  the embedding path and fails on exactly this. But ``ci.yml`` runs on push and
  pull request only, and ``main`` had not been pushed to since 2026-12-12, three
  days before 1.0.0 shipped. The scheduled jobs were the only ones running.

So this file is not closing a coverage gap; it is a better signal for the same
break. Three ``AttributeError``s surfacing from inside engine payload assertions
tell you something is wrong; this tells you what, and what to do about it.

It is deliberately the cheap check. Actually embedding a document would download
an ~80 MB ONNX model on first use, which is not something to put in front of
every pull request. Asserting that the methods chromadb calls still exist costs
microseconds and catches the same break.

If this fails, do not "fix" it by patching the assertion. Either tokenizers moved
again, or chromadb was upgraded to a release built against the 1.x API — in which
case the `tokenizers<1.0` cap in requirements.txt is what should go, and the
dogfood suites are what should judge the result.
"""

import pytest

# The exact calls in chromadb/utils/embedding_functions/onnx_mini_lm_l6_v2.py,
# as of chromadb 1.5.9 (lines 213-214).
REQUIRED_TOKENIZER_METHODS = ("enable_truncation", "enable_padding")


def test_tokenizer_still_exposes_the_methods_chroma_calls():
    tokenizers = pytest.importorskip(
        "tokenizers", reason="embedding extras not installed in this environment"
    )

    missing = [
        name
        for name in REQUIRED_TOKENIZER_METHODS
        if not hasattr(tokenizers.Tokenizer, name)
    ]

    assert not missing, (
        f"tokenizers {tokenizers.__version__} no longer provides "
        f"Tokenizer.{', Tokenizer.'.join(missing)}. chromadb's ONNXMiniLM_L6_V2 "
        "calls these, so every embedding write will raise AttributeError at call "
        "time — construction still succeeds, which is why get_embedding_function() "
        "cannot fall back past it. Check whether chromadb now targets the 1.x API: "
        "if it does, drop the `tokenizers<1.0` cap in requirements.txt and this "
        "guard together."
    )


def test_chroma_onnx_embedder_is_importable_and_constructible():
    """Construction is cheap — the model download happens on first call, not here.

    Worth asserting anyway: ``get_embedding_function()`` swallows construction
    failures and silently returns ``None``, which degrades every schema search to
    Chroma's slower per-call default without anything going red.
    """
    pytest.importorskip(
        "chromadb", reason="embedding extras not installed in this environment"
    )
    from chromadb.utils import embedding_functions

    assert embedding_functions.ONNXMiniLM_L6_V2() is not None
