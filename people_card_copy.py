"""Keep the public biography-card summaries consistent across the site."""

from html import escape
import json
import re


CARD_PAGES = (
    "index.html",
    "people/index.html",
    "people/jp/index.html",
    "people/cn/index.html",
    "people/tw/index.html",
    "people/us/index.html",
)

# Counts refer to the numbered main shots in each work's timeline.
BIOGRAPHIES = {
    "yonai-mitsumasa": (23, "米內光政反對日本加入三國同盟。內閣總辭後，他重返海軍省，在戰爭最後關頭參與終戰決策。"),
    "inoue": (22, "井上成美指揮日軍從拉包爾出擊，力圖攻取莫士比港。珊瑚海上，雙方航艦未曾照面，戰局卻已改變。"),
    "togo-heihachiro": (24, "從赴英習海到指揮聯合艦隊，跟著東鄉平八郎走過旅順、黃海與對馬海峽。"),
    "nagumo-chuichi": (24, "從珍珠港到中途島，看南雲忠一如何指揮日本航艦部隊，以及戰局如何在一次次出擊之間逆轉。"),
    "guan-yu": (22, "以《三國演義》為主線，從溫酒斬華雄、千里走單騎到敗走麥城，重現關羽的抉擇與結局。"),
    "dwight-eisenhower": (22, "從二戰指揮盟軍到入主白宮，艾森豪在盟友、州權與冷戰對手之間作出抉擇。軍事與政治各 11 鏡。"),
    "oda-nobunaga": (22, "從桶狹間與長篠到本能寺，織田信長逐步打破戰國的權力格局，最終在部將倒戈中迎來結局。"),
    "chinggis-khan": (23, "從草原結盟到北境攻城與西征，追蹤成吉思汗如何建立權力，以及征服如何改變邊城。"),
    "duan-qirui": (23, "從小站練兵、府院之爭到三一八慘案，段祺瑞的軍政生涯串起北洋時代的權力衝突。"),
    "wen-tianxiang": (22, "南宋危局中，文天祥起兵勤王，兵敗被俘後仍拒絕降元。全片從救國行動寫到他在囚途中的抉擇。"),
    "hisaichi-terauchi": (22, "以西貢交刀開場，回看寺內壽一接掌南方軍、指揮南進，以及日軍戰敗後的受降。"),
    "tomoyuki-yamashita": (22, "從新加坡受降到呂宋戰事，再到碧瑤投降與戰後審判，呈現山下奉文戰時與戰後的轉折。"),
    "chiang-ching-kuo": (22, "從黨國情治與十大建設，到黨外運動與解嚴，看蔣經國時代的治理與政治轉型。"),
    "franklin-roosevelt": (22, "羅斯福在大蕭條中推動新政，後來帶領美國走入二戰。全片串起國內改革與戰時決策。"),
    "nogi-maresuke": (22, "從南臺灣到日俄戰爭的旅順圍城，透過二〇三高地等場景回看乃木希典的指揮與戰事代價。"),
    "kabayama-sukenori": (22, "從甲午海戰到出任首任臺灣總督，樺山資紀的經歷串起黃海、基隆、八卦山與六堆。"),
    "xu-da": (23, "從採石渡江、鄱陽湖與圍平江，到北伐攻入大都，最後回到徐達在漠北受挫的戰局。"),
    "chiang-kai-shek": (23, "從黃埔建軍、抗日戰爭到遷臺後的古寧頭與臺海攻防，呈現蔣中正軍事生涯的轉折。"),
    "ito-hirobumi": (23, "從明治制憲、下關議和到韓國外交權之爭與哈爾濱遇刺，串起伊藤博文參與的憲政建設與帝國擴張。"),
    "lee-teng-hui": (22, "從野百合學運、國會改選到總統直選與首次政黨輪替，回看李登輝任內的重要民主轉型。"),
    "yamamoto": (24, "從珍珠港、中途島到布干維爾島，追蹤山本五十六的戰時決策如何改變太平洋戰局。"),
    "macarthur": (24, "從重返雷伊泰、東京灣受降到仁川登陸，最後回到麥克阿瑟與杜魯門對韓戰指揮權的衝突。"),
}
ISSUE = re.compile(r'<article\s+class="issue"(?:\s[^>]*)?>.*?</article>', re.DOTALL)
ISSUE_BODY = '<div class="issue-body">'
WORK_LINK = re.compile(r'href="/works/([a-z0-9-]+)/[^"]*"')
DESCRIPTION = re.compile(r'(<p class="issue-description">).*?(</p>)', re.DOTALL)


def duration_label(shots):
    return f"3 分鐘 · {shots} 鏡"


def update_cards(source):
    def replace_card(match):
        card = match[0]
        cover, separator, body = card.partition(ISSUE_BODY)
        work = WORK_LINK.search(body)
        if not work or work[1] not in BIOGRAPHIES:
            return card
        slug = work[1]
        shots, summary = BIOGRAPHIES[slug]
        description = f"{escape(summary)} {duration_label(shots)}"
        body, descriptions = DESCRIPTION.subn(
            lambda text: text[1] + description + text[2], body
        )
        if descriptions != 1:
            raise ValueError(f"Expected one public synopsis for {slug}")
        for label in ("開啟製作手冊", "開啟作品"):
            body = body.replace(f">{label}</a>", ">開啟人物誌</a>")
        if slug == "yonai-mitsumasa":
            body = body.replace(">看 23 鏡新版八宮格</a>", f">看 {shots} 鏡分鏡</a>")
        return cover + separator + body

    return ISSUE.sub(replace_card, source.decode("utf-8")).encode("utf-8")


def update_catalog(source):
    catalog = json.loads(source)
    for work in catalog["works"]:
        slug = work["url"].split("/")[2]
        if slug in BIOGRAPHIES:
            shots, summary = BIOGRAPHIES[slug]
            work.update(meta=duration_label(shots), text=summary)
    return (json.dumps(catalog, ensure_ascii=False, indent=2) + "\n").encode("utf-8")
