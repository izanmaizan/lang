from app import context


def test_budget_uses_tokens():
    history = [("user", "kata " * 200), ("assistant", "balas " * 200)]
    built = context.build("sistem", "pertanyaan", history=history, budget=300, history_budget=100)
    assert built.meta["tokens_in"] <= 300
    assert built.tokens() <= 300


def test_priority_order():
    built = context.build("SISTEM", "PERTANYAAN", history=[("user", "lama")], budget=1000)
    assert built.system == "SISTEM"
    assert built.question == "PERTANYAAN"
    assert built.history[-1] == ("user", "lama")


def test_compaction_keeps_recent():
    history = [("user", f"pesan lama nomor {i} " + "x" * 80) for i in range(20)]
    built = context.build("sistem", "tanya", history=history, budget=2000, history_budget=120)
    assert built.meta["history_summarized"] > 0
    assert built.history[0][1].startswith("[ringkasan")
    assert "pesan lama nomor 19" in built.history[-1][1]


def test_truncate_has_marker():
    text = "awal " + "isi " * 500 + " akhir"
    out = context.truncate(text, 50)
    assert context.TRUNC_MARK.strip() in out
    assert context.count(out) <= 60


def test_dedup_chunks():
    assert context.dedup(["a b", "A  B", "lain", "lain"]) == ["a b", "lain"]


def test_chunks_respect_budget():
    chunks = ["potongan " * 300 for _ in range(5)]
    built = context.build("sistem", "tanya", retrieved=chunks, budget=400)
    assert built.meta["tokens_in"] <= 400
    assert built.meta["chunks_included"] >= 1
