"""The agent loop with a scripted model: no network, no real model."""
from regagent import relevance
from regagent.current import Current

CUR = Current({"": "", "2": "Kapsam\nMADDE 2- (1) Bu Yönetmelik sığır yetiştiricilerini kapsar. Koyun ve keçi kapsam dışındadır.",
               "8/a": "Test\nMADDE 8/A- (Ek:RG-1/2/2026-33000) (1) Test yılda iki kez yapılır."})
CHANGES = [{"article": "8/a", "action": "add", "old": "", "new": "MADDE 8/A- (1) Test yılda iki kez yapılır.", "quote": "Aşağıdaki madde eklenmiştir."}]


def script(*steps):
    todo = list(steps)
    return lambda messages, tools: {"content": "", "tool_calls": [{"function": {"name": todo[0][0], "arguments": todo.pop(0)[1]}}]}


def ask(*steps):
    return relevance.decide("Koyun yetiştiriyorum.", "X YÖNETMELİĞİ", CUR, CHANGES, script(*steps))


def test_answer_with_a_real_sentence_is_accepted():
    v = ask(("read_article", {"article": "Madde 2"}), ("answer", {"affected": "no", "article": "2", "quote": "Koyun ve keçi kapsam dışındadır.", "explanation": ""}))
    assert (v.affected, v.article, v.refused, v.opened) == (False, "2", 0, ["2"])


def test_invented_sentence_is_sent_back():
    v = ask(("answer", {"affected": "yes", "article": "2", "quote": "Koyun sahipleri de test yaptırır.", "explanation": ""}),
            ("answer", {"affected": "no", "article": "2", "quote": "Koyun ve keçi kapsam dışındadır", "explanation": ""}))
    assert (v.affected, v.refused) == (False, 1)


def test_wrong_article_number_is_corrected_from_the_sentence():
    v = ask(("answer", {"affected": "yes", "article": "5", "quote": "Test yılda iki kez yapılır.", "explanation": ""}))
    assert v.article == "8/a"


def test_not_sure_and_running_out_of_steps_go_to_a_person():
    assert ask(("not_sure", {"reason": "belirsiz"})).affected is None
    assert ask(*[("read_article", {"article": "99"})] * 7).affected is None


def test_article_names():
    assert [relevance.key(x) for x in ("Madde 8/A", "8/A", "Ek 1", "GEÇİCİ 15", "8 inci madde", "Madde 12/B")] == ["8/a", "8/a", "ek 1", "geçici 15", "8", "12/b"]
