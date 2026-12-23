"""The agent loop with a scripted model: no network, no real model."""
import json

from regagent import relevance
from regagent.current import Current

CUR = Current({"": "", "2": "Kapsam\nMADDE 2- (1) Bu Yönetmelik sığır yetiştiricilerini kapsar. Koyun ve keçi kapsam dışındadır.",
               "8/a": "Test\nMADDE 8/A- (Ek:RG-1/2/2026-33000) (1) Test yılda iki kez yapılır."})
CHANGES = [{"article": "8/a", "action": "add", "old": "", "new": "MADDE 8/A- (1) Test yılda iki kez yapılır.", "quote": "Aşağıdaki madde eklenmiştir."}]


def script(*steps):
    todo = list(steps)
    return lambda messages, schema: json.dumps({"action": todo[0][0], **todo.pop(0)[1]})


def ask(*steps):
    return relevance.decide("Koyun yetiştiriyorum.", "X YÖNETMELİĞİ", CUR, CHANGES, script(*steps))


def test_answer_that_points_at_a_shown_passage_is_accepted():
    v = ask(("read_article", {"article": "Madde 2"}), ("answer", {"in_scope": "no", "changes": {"D1": "yes"}, "evidence": "2.1", "explanation": ""}))
    assert (v.affected, v.article, v.refused, v.opened) == (False, "2", 0, ["2"])


def test_pointing_at_a_passage_it_never_saw_is_sent_back():
    v = ask(("answer", {"in_scope": "yes", "changes": {"D1": "yes"}, "evidence": "8/a.2", "explanation": ""}),
            ("answer", {"in_scope": "no", "changes": {"D1": "yes"}, "evidence": "[2.1]", "explanation": ""}))
    assert (v.affected, v.refused) == (False, 1)


def test_a_change_can_be_the_evidence():
    v = ask(("answer", {"in_scope": "yes", "changes": {"D1": "yes"}, "evidence": "D1", "explanation": ""}))
    assert (v.article, v.quote) == ("8/a", "Aşağıdaki madde eklenmiştir.")


def test_not_sure_and_running_out_of_steps_go_to_a_person():
    assert ask(("not_sure", {"explanation": "belirsiz"})).affected is None
    assert ask(*[("read_article", {"article": "99"})] * 5).affected is None


def test_in_scope_but_the_change_is_about_something_else():
    assert ask(("answer", {"in_scope": "yes", "changes": {"D1": "no"}, "evidence": "D1", "explanation": ""})).affected is False


def test_doubt_about_a_change_goes_to_a_person():
    assert ask(("answer", {"in_scope": "yes", "changes": {"D1": "maybe"}, "evidence": "D1", "explanation": ""})).affected is None


def test_the_reader_sees_the_change_not_the_scope_article():
    assert ask(("answer", {"in_scope": "yes", "changes": {"D1": "yes"}, "evidence": "2.1", "explanation": ""})).article == "8/a"


def test_the_server_only_allows_articles_that_exist_and_passages_that_were_shown():
    seen = []
    def model(messages, schema):
        seen.append(schema)
        return json.dumps([{"action": "read_article", "article": "8/a"}, {"action": "not_sure", "explanation": ""}][len(seen) - 1])
    relevance.decide("x", "X", CUR, CHANGES, model)
    assert seen[0]["anyOf"][0]["properties"]["article"]["enum"] == ["8/a"]
    assert seen[1]["anyOf"][0]["properties"]["evidence"]["enum"] == ["2.1", "D1", "8/a.1"]


def test_scope_article_is_shown_first():
    assert relevance.scope(CUR) == "2"


def test_article_names():
    assert [relevance.key(x) for x in ("Madde 8/A", "8/A", "Ek 1", "GEÇİCİ 15", "8 inci madde", "Madde 12/B")] == ["8/a", "8/a", "ek 1", "geçici 15", "8", "12/b"]
