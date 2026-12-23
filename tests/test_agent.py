import json

from regagent.agent import read
from regagent.amendment import Article
from regagent.current import Current

ORDER = Article(4, ["Aynı Yönetmeliğin dördüncü bölümünde geçen “on” sözü “yirmi” olmuştur; bu, 9 uncu madde içindir."])
CUR = Current({"": "", "9": "Madde 9 - on"})


def scripted(*calls):
    """A stand-in for the model that replays fixed tool calls and keeps what it was told."""
    seen, left = [], list(calls)

    def model(messages):
        seen.append(messages[-1]["content"])
        name, args = left.pop(0)
        return {"content": "", "tool_calls": [{"id": "1", "function": {"name": name, "arguments": json.dumps(args)}}]}

    return model, seen


def change(new):
    return {"changes": [{"article": "9", "action": "replace_phrase", "place": "", "old": "on", "new": new}]}


def test_wording_that_is_not_in_the_order_is_sent_back_and_corrected():
    model, seen = scripted(("read_article", {"article": "9"}), ("propose_changes", change("otuz")), ("propose_changes", change("yirmi")))
    got = read(ORDER, CUR, model)
    assert got.status == "read" and got.changes[0].new == "yirmi"
    assert seen[1] == "Madde 9 - on" and "not in the gazette text" in seen[2]


def test_a_model_that_never_gets_it_right_ends_in_review():
    model, _ = scripted(*[("propose_changes", change("otuz"))] * 3)
    got = read(ORDER, CUR, model, steps=3)
    assert got.status == "review" and got.changes == []


def test_not_sure_goes_to_review_with_the_reason():
    model, _ = scripted(("not_sure", {"reason": "two readings"}))
    assert read(ORDER, CUR, model).reason == "two readings"
