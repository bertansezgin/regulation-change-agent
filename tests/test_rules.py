from regagent.amendment import Article, split_articles
from regagent.guard import problems
from regagent.rules import read


def changes(*lines):
    return [(c.article, c.action, c.old, c.new) for c in read(Article(1, list(lines)))]


def test_replaced_article_keeps_new_text():
    got = changes("Aynı Yönetmeliğin 14 üncü maddesi aşağıdaki şekilde değiştirilmiştir.", "“MADDE 14- (1) Yeni metin.”")
    assert got == [("14", "replace", "", "MADDE 14- (1) Yeni metin.")]


def test_phrase_change_in_a_list_of_articles():
    got = changes("Aynı Yönetmeliğin 1 inci, 5 inci ve geçici 2 nci maddelerinde yer alan “önlisans” ibareleri “ön lisans” şeklinde değiştirilmiştir.")
    assert [g[0] for g in got] == ["1", "5", "geçici 2"]
    assert {g[1:] for g in got} == {("replace_phrase", "önlisans", "ön lisans")}


def test_two_orders_in_one_sentence_keep_the_article():
    got = changes(
        "Aynı Yönetmeliğin 6 ncı maddesinin ikinci cümlesi aşağıdaki şekilde değiştirilmiş ve dördüncü fıkrasında yer alan “görevlilerine” ibaresi “elemanlarına” şeklinde değiştirilmiştir.",
        "“Yeni cümle.”",
    )
    assert got == [("6", "replace", "", "Yeni cümle."), ("6", "replace_phrase", "görevlilerine", "elemanlarına")]


def test_new_article_takes_its_number_from_the_new_text():
    got = changes("Aynı Yönetmeliğe 10 uncu maddesinden sonra gelmek üzere aşağıdaki madde eklenmiştir.", "“MADDE 10/A- (1) Metin.”")
    assert got == [("10/a", "add", "", "MADDE 10/A- (1) Metin.")]


def test_letter_article_without_ordinal_suffix():
    assert changes("Aynı Yönetmeliğin 19/A maddesinin ikinci fıkrası yürürlükten kaldırılmıştır.") == [("19/a", "repeal", "", "")]


def test_article_number_inside_new_text_does_not_start_an_article():
    arts = split_articles(["MADDE 1- Aynı Yönetmeliğin 3 üncü maddesi aşağıdaki şekilde değiştirilmiştir.", "“MADDE 2- (1) Bu metin alıntıdır.”", "MADDE 2- Bu Yönetmelik yayımı tarihinde yürürlüğe girer."])
    assert [a.number for a in arts] == [1, 2] and len(arts[0].lines) == 2


def test_guard_rejects_wording_that_is_not_in_the_source():
    art = Article(1, ["Aynı Yönetmeliğin 5 inci maddesinde yer alan “on” ibaresi “yirmi” şeklinde değiştirilmiştir."])
    c = read(art)[0]
    assert problems(c, art) == []
    c.new = "otuz"
    assert problems(c, art) == ["the new wording is not in the gazette text"]


def test_changes_inside_an_annex_are_not_mistaken_for_articles():
    got = changes("Aynı Tebliğin Ek I’inde yer alan 2 nci ve 9 uncu maddeler aşağıdaki şekilde değiştirilmiştir.", "“2. Yeni.”")
    assert {g[0] for g in got} == {"annex"}


def test_article_number_in_the_name_of_the_regulation_is_ignored():
    got = changes("15/9/2018 tarihli ve 30536 sayılı Resmî Gazete’de yayımlanan 6102 Sayılı Kanunun 376 ncı Maddesinin Uygulanmasına İlişkin Tebliğin geçici 1 inci maddesinde yer alan “1/1/2027” ibaresi “1/1/2028” şeklinde değiştirilmiştir.")
    assert [g[0] for g in got] == ["geçici 1"]


def test_each_phrase_keeps_its_own_article():
    got = changes("Aynı Yönetmeliğin 4 üncü ve 15 inci maddelerinde yer alan “A” ibareleri “B” şeklinde, 4 üncü maddesinde yer alan “C” ibaresi “D” şeklinde değiştirilmiştir.")
    assert [(g[0], g[3]) for g in got] == [("4", "B"), ("15", "B"), ("4", "D")]


def test_added_articles_are_split():
    got = changes("Aynı Yönetmeliğe aşağıdaki geçici maddeler eklenmiştir.", "“Başlık bir", "GEÇİCİ MADDE 2- (1) Bir.", "Başlık iki", "GEÇİCİ MADDE 3- (1) İki.”")
    assert [(g[0], g[3].split("\n")[0]) for g in got] == [("geçici 2", "Başlık bir"), ("geçici 3", "Başlık iki")]
