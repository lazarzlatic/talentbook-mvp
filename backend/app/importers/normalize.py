"""Matching of free-text names from public sources (ALIMS: Serbian, ClinicalTrials.gov: English)
to canonical institutions, sites (clinics) and MKB-10 indications.

Everything is matched on folded text (lower case, no diacritics: "Niška Banja" -> "niska banja").
The lists are curated for Serbia and are meant to grow: unmatched names are reported in import_run.
"""

import re
from dataclasses import dataclass

from ..textutil import fold


def norm(text: str) -> str:
    """Folded, punctuation-free text for matching."""
    t = fold(text or "")
    t = re.sub(r"[\"'’‘“”„«»`´]", " ", t)
    t = re.sub(r"[^a-z0-9/]+", " ", t)
    return " ".join(t.split())


# ------------------------------------------------------------------ institutions
@dataclass(frozen=True)
class Institution:
    name: str
    city: str
    patterns: tuple[str, ...]
    aliases: tuple[str, ...] = ()
    is_public: bool = True


# Order matters: more specific patterns first (e.g. "Dr Dragiša Mišović - Dedinje" before "Dedinje").
INSTITUTIONS: list[Institution] = [
    Institution("Kliničko-bolnički centar „Dr Dragiša Mišović – Dedinje“", "Beograd", (r"misovic",), ("KBC Dr Dragiša Mišović",)),
    Institution("Institut za kardiovaskularne bolesti „Dedinje“", "Beograd",
                (r"kardiovaskularne bolesti dedinje", r"cardiovascular\w* (diseases )?dedinje", r"dedinje cardiovascular", r"institut\w* .*dedinje", r"\bdedinje\b"),
                ("Institut Dedinje",)),
    Institution("Institut za kardiovaskularne bolesti Vojvodine", "Sremska Kamenica",
                (r"(kardiovaskularne bolesti|cardiovascular diseases?) (of )?vojvodin", r"ikvbv"), ("IKVBV",)),
    Institution("Institut za plućne bolesti Vojvodine", "Sremska Kamenica",
                (r"(plucne bolesti|pulmonary diseases?|lung diseases?|pulm\w* diseases?) (of )?vojvodin", r"ipbv"), ("IPBV",)),
    Institution("Institut za onkologiju Vojvodine", "Sremska Kamenica",
                (r"onkologiju vojvodin", r"oncology (institute )?(of )?vojvodin", r"institut\w* (of|za) (oncology|onkologiju) vojvodin"), ()),
    Institution("Institut za onkologiju i radiologiju Srbije", "Beograd",
                (r"onkologiju i radiologiju", r"oncology and radiology", r"onc/rad", r"\biors\b"), ("IORS",)),
    Institution("Institut za zdravstvenu zaštitu dece i omladine Vojvodine", "Novi Sad",
                (r"dece i omladine vojvodin", r"child(ren)? and youth health ?care", r"health ?care of children and adolescents", r"children and youth health care institute"), ()),
    Institution("Institut za zdravstvenu zaštitu majke i deteta Srbije „Dr Vukan Čupić“", "Beograd",
                (r"vukan", r"majke i deteta", r"mother and child"), ()),
    Institution("Univerzitetska dečja klinika", "Beograd", (r"tirsova", r"univerzitetska decja", r"university children", r"childrens university hospital"), ()),
    Institution("Klinika za neurologiju i psihijatriju za decu i omladinu", "Beograd",
                (r"neurologiju i psihijatriju za decu", r"neurology and psychiatry for children"), ()),
    Institution("Institut za reumatologiju", "Beograd", (r"institut\w* (za|of) (reumatologiju|rheumatology)", r"rheumatology institute"), ()),
    Institution("Institut za mentalno zdravlje", "Beograd", (r"mentalno zdravlje", r"mental health"), ()),
    Institution("Institut za lečenje i rehabilitaciju „Niška Banja“", "Niška Banja", (r"niska banja",), ("Institut Niška Banja",)),
    Institution("Specijalna bolnica za psihijatrijske bolesti „Kovin“", "Kovin", (r"\bkovin\b",), ()),
    Institution("Specijalna bolnica za psihijatrijske bolesti „Gornja Toponica“", "Niš", (r"toponic",), ()),
    Institution("Specijalna bolnica za psihijatrijske bolesti „Sveti Vračevi“", "Novi Kneževac", (r"vracevi",), ()),
    Institution("Specijalna bolnica za reumatske bolesti Novi Sad", "Novi Sad", (r"(reumatske bolesti|rheumatic diseases) novi sad",), ()),
    Institution("Gradski zavod za plućne bolesti i tuberkulozu", "Beograd", (r"gradski zavod za plucne", r"municipal institute for (lung|pulmonary)", r"city institute for (lung|pulmonary)"), ()),
    Institution("Zavod za plućne bolesti i tuberkulozu Niš", "Niš", (r"zavod za plucne bolesti i tuberkulozu nis",), ()),
    Institution("Vojnomedicinska akademija", "Beograd", (r"vojnomedicinsk", r"military medical academy", r"\bvma\b"), ("VMA",)),
    Institution("Kliničko-bolnički centar „Bežanijska kosa“", "Beograd", (r"bezanijsk",), ("KBC Bežanijska kosa",)),
    Institution("Kliničko-bolnički centar „Zvezdara“", "Beograd", (r"zvezdar",), ("KBC Zvezdara",)),
    Institution("Kliničko-bolnički centar Zemun", "Beograd", (r"(klinicko bolnicki|klinicki|clinical hospital|clinical) cent\w* zemun", r"kbc zemun", r"zemun clinical"), ("KBC Zemun",)),
    Institution("Univerzitetski klinički centar Kragujevac", "Kragujevac",
                (r"(klinicki centar|clinical cent\w*|clin cent\w*|ukc|kc)( of)? kragujev",), ("UKC Kragujevac", "KC Kragujevac")),
    Institution("Univerzitetski klinički centar Niš", "Niš",
                (r"(klinicki centar|clinical cent\w*|clin cent\w*|ukc|kc)( of)? nis\b",), ("UKC Niš", "KC Niš")),
    Institution("Univerzitetski klinički centar Vojvodine", "Novi Sad",
                (r"(klinicki centar|clinical cent\w*|clin cent\w*|ukc|kc)( of)? vojvodin",), ("UKC Vojvodine", "KC Vojvodine")),
    Institution("Univerzitetski klinički centar Srbije", "Beograd",
                (r"(klinicki centar|clinical cent\w*|ukc|kc)( of)? srbij", r"clinical cent\w* (of )?serbia", r"\bkcs\b", r"institute of hematology", r"pasterova",
                 r"endocrinology,? diabetes and metabolism diseases clinic"),
                ("UKC Srbije", "KC Srbije", "Klinički centar Srbije")),
    Institution("Opšta bolnica „Medicinski sistem Beograd“ (MSB)", "Beograd", (r"medicinski sistem beograd", r"\bmsb\b"), (), False),
    Institution("Opšta bolnica Euromedik", "Beograd", (r"euromedik",), (), False),
    Institution("Opšta bolnica Acibadem Bel Medic", "Beograd", (r"bel medic", r"acibadem"), (), False),
    Institution("Opšta bolnica „Đorđe Joanović“ Zrenjanin", "Zrenjanin", (r"joanovic",), ()),
    Institution("Opšta bolnica „Dr Radivoj Simonović“ Sombor", "Sombor", (r"radivoj simonovic",), ()),
]

# "Opšta bolnica X" / "Zdravstveni centar X" / "General Hospital X" by town
TOWNS = {
    "pancevo": "Pančevo", "sremska mitrovica": "Sremska Mitrovica", "leskovac": "Leskovac", "vrsac": "Vršac",
    "krusevac": "Kruševac", "subotica": "Subotica", "zajecar": "Zaječar", "valjevo": "Valjevo", "cuprija": "Ćuprija",
    "jagodina": "Jagodina", "vranje": "Vranje", "cacak": "Čačak", "sabac": "Šabac", "kikinda": "Kikinda",
    "sombor": "Sombor", "novi pazar": "Novi Pazar", "smederevo": "Smederevo", "pozarevac": "Požarevac",
    "kraljevo": "Kraljevo", "loznica": "Loznica", "uzice": "Užice", "zrenjanin": "Zrenjanin", "vrbas": "Vrbas",
    "pirot": "Pirot", "prokuplje": "Prokuplje", "aleksinac": "Aleksinac", "paracin": "Paraćin", "gornji milanovac": "Gornji Milanovac",
}
CITY_EN = {"belgrade": "Beograd", "beograd": "Beograd", "kamenitz": "Sremska Kamenica", "sremska kamenica": "Sremska Kamenica",
           "nis": "Niš", "novi sad": "Novi Sad", "kragujevac": "Kragujevac", "zemun": "Beograd", "niska banja": "Niška Banja"}

GENERIC_SITE = re.compile(
    r"^(|research site|clinical (study |trial )?site|study site|trial site|investigat\w* site.*|site( number)?\b.*|"
    r".*investigat\w* site|.*clinical site|rs ?\d+|belgrade|serbia|local institution.*|university of belgrade)$"
)
HEALTHCARE_WORDS = re.compile(r"hospital|clinic|klinik|bolnic|cent(er|re|ar)|institut|zavod|dom zdravlja|poliklinik|medical|health")


def city_name(raw: str | None) -> str | None:
    if not raw:
        return None
    key = norm(re.sub(r"\(.*?\)", "", raw))
    return CITY_EN.get(key) or TOWNS.get(key) or raw.strip()


# Towns where the general hospital is part of a health centre (or has its own name)
TOWN_CANON = {"uzice": "Zdravstveni centar Užice", "valjevo": "Zdravstveni centar Valjevo", "zajecar": "Zdravstveni centar Zaječar",
              "vranje": "Zdravstveni centar Vranje"}
# "University Clinical Center" / "Clinical Center" without a town name: use the location's city
UNIVERSITY_CENTERS = {"Beograd": "Univerzitetski klinički centar Srbije", "Niš": "Univerzitetski klinički centar Niš",
                      "Kragujevac": "Univerzitetski klinički centar Kragujevac", "Novi Sad": "Univerzitetski klinički centar Vojvodine"}
CITY_INSTITUTES = {("Sremska Kamenica", r"cardiovascular|kardiovaskular"): "Institut za kardiovaskularne bolesti Vojvodine",
                   ("Sremska Kamenica", r"pulmonary|plucn|lung"): "Institut za plućne bolesti Vojvodine",
                   ("Sremska Kamenica", r"oncolog|onkolog"): "Institut za onkologiju Vojvodine"}


def _by_name(name: str) -> Institution | None:
    return next((i for i in INSTITUTIONS if i.name == name), None)


def match_institution(text: str, city: str | None = None) -> Institution | None:
    t = norm(text)
    for inst in INSTITUTIONS:
        if any(re.search(p, t) for p in inst.patterns):
            return inst
    m = re.search(r"(opsta bolnica|general hospital|zdravstveni centar|health cent\w*)( [a-z]+)*", t)
    if m:
        for key, town in TOWNS.items():
            if re.search(rf"\b{key}\b", t):
                if key == "zrenjanin":
                    return _by_name("Opšta bolnica „Đorđe Joanović“ Zrenjanin")
                if key == "sombor":
                    return _by_name("Opšta bolnica „Dr Radivoj Simonović“ Sombor")
                if key in TOWN_CANON:
                    return Institution(TOWN_CANON[key], town, (), ())
                prefix = "Zdravstveni centar" if m.group(1).startswith(("zdravstveni", "health")) else "Opšta bolnica"
                return Institution(f"{prefix} {town}", town, (), ())
    if city:
        for (c, pattern), name in CITY_INSTITUTES.items():
            if city == c and re.search(pattern, t):
                return _by_name(name)
        if city in UNIVERSITY_CENTERS and re.search(r"univerzitetski klinicki centar|university clinical cent|^clinical cent\w*$|klinicki centar$", t):
            return _by_name(UNIVERSITY_CENTERS[city])
    return None


def is_generic_site(facility: str | None) -> bool:
    return bool(GENERIC_SITE.match(norm(facility or "")))


def looks_like_healthcare(text: str) -> bool:
    return bool(HEALTHCARE_WORDS.search(norm(text)))


def display_name(raw: str) -> str:
    """'OPŠTA BOLNICA KRUŠEVAC' -> 'Opšta bolnica Kruševac'; mixed-case names stay as they are."""
    s = " ".join(raw.replace("NjE", "NJE").replace("LjE", "LJE").split()).strip(" ,;")
    s = s.replace("Nj", "NJ") if s.isupper() else s
    if s.upper() != s:
        return s
    words = s.lower().split()
    small = {"za", "i", "u", "sa", "na", "od", "of", "and", "for", "the"}
    out = [w if (i and w in small) else w[:1].upper() + w[1:] for i, w in enumerate(words)]
    return " ".join(out)


# ------------------------------------------------------------------ sites (clinics)
CLINICS: list[tuple[str, str]] = [
    (r"kardiohirurg|cardiac surg|cardiosurg|kardijaln\w* hirurg|kardiovaskularn\w* hirurg|cardiovascular surg", "Klinika za kardiohirurgiju"),
    (r"endokrin|endocrin|dijabet|diabet", "Klinika za endokrinologiju, dijabetes i bolesti metabolizma"),
    (r"hematolog", "Klinika za hematologiju"),
    (r"onkolog|oncolog", "Klinika za onkologiju"),
    (r"pulmolog|pulmonol|plucn|pneumoftiz|\blung|respirat|tuberkul|astm", "Klinika za pulmologiju"),
    (r"gastroenterol|hepatol|gastro", "Klinika za gastroenterologiju i hepatologiju"),
    (r"nefrolog|nephrol|dijaliz|dialys", "Klinika za nefrologiju"),
    (r"reumatol|rheumat", "Klinika za reumatologiju"),
    (r"psihijatr|psychiat", "Klinika za psihijatriju"),
    (r"neurolog|neurol", "Klinika za neurologiju"),
    (r"kardiolog|cardiol|kardiovaskular|cardiovascular|koronar|coronary|srcan|cardiac", "Klinika za kardiologiju"),
    (r"dermat|kozn|venerol", "Klinika za dermatovenerologiju"),
    (r"infektiv|infect|tropsk", "Klinika za infektivne i tropske bolesti"),
    (r"alergol|allerg|imunolog|immunol", "Klinika za alergologiju i imunologiju"),
    (r"urolog", "Klinika za urologiju"),
    (r"oftalm|ophthalm|ocne bolest|\beye\b", "Klinika za očne bolesti"),
    (r"otorinolaring|\borl\b|uvo grlo|\bent\b", "Klinika za otorinolaringologiju"),
    (r"ginekol|gynec|akuser|obstet", "Klinika za ginekologiju i akušerstvo"),
    (r"pedijatr|pediatr", "Klinika za pedijatriju"),
    (r"anesteziol|anesthes|reanim|intenzivn", "Klinika za anesteziologiju i intenzivno lečenje"),
    (r"rehabilit", "Klinika za rehabilitaciju"),
    (r"hirurg|surg", "Klinika za hirurgiju"),
    (r"intern\w* (medicin|bolest)|internal|internist", "Klinika za internu medicinu"),
]
NO_CLINIC = "Ustanova (klinika nije navedena)"
CLINIC_WORDS = re.compile(r"klinik|odeljenj|sluzb|odsek|centar za|kabinet|sektor|clinic|department|dept|unit|ward|division")


def match_clinic(text: str) -> str | None:
    t = norm(text)
    for pattern, name in CLINICS:
        if re.search(pattern, t):
            return name
    return None


# ------------------------------------------------------------------ indications (MKB-10)
# (regex on folded text, MKB-10 code). Serbian (ALIMS titles) and English (ClinicalTrials.gov conditions).
# Ordered from specific to general; the first match wins.
INDICATIONS: list[tuple[str, str]] = [
    (r"nesitnocelijsk|non.?small.?cell|nsclc", "C34"),
    (r"sitnocelijsk|small.?cell lung|sclc", "C34"),
    (r"karcinom\w* pluca|lung cancer|lung carcinoma|lung neoplasm|tumor\w* pluca", "C34"),
    (r"hepatocelularn|hepatocellular", "C22.0"),
    (r"kolorektaln|colorectal|colon cancer|rectal cancer", "C18"),
    (r"karcinom\w* dojk|breast cancer|breast neoplasm|breast carcinoma", "C50"),
    (r"karcinom\w* prostat|prostate cancer|prostatic neoplasm|prostate carcinoma", "C61"),
    (r"karcinom\w* zelu|gastric cancer|stomach cancer|gastric adenocarcinoma", "C16"),
    (r"pankreas|pancrea\w* (cancer|adenocarcinoma|neoplasm)", "C25"),
    (r"jajnik|ovarian (cancer|carcinoma|neoplasm)", "C56"),
    (r"bubre\w* (karcinom|celij)|renal cell", "C64"),
    (r"melanom", "C43"),
    (r"urotel|bladder cancer|karcinom\w* mokracn", "C67"),
    (r"glave i vrata|head and neck", "C76.0"),
    (r"multipl\w* mijelom|multiple myeloma|myeloma", "C90.0"),
    (r"hronicn\w* limfocitn\w* leukemij|chronic lymphocytic", "C91.1"),
    (r"akutn\w* mijeloidn\w* leukemij|acute myeloid", "C92.0"),
    (r"hronicn\w* mijeloidn\w* leukemij|chronic myeloid", "C92.1"),
    (r"akutn\w* limfoblastn|acute lymphoblastic", "C91.0"),
    (r"hodgkin(ov)? limfom|hodgkin lymphoma|hodgkin disease", "C81"),
    (r"limfom|lymphoma", "C85"),
    (r"mijelodisplazn|myelodysplastic", "D46"),
    (r"plucn\w* arterijsk\w* hipertenzij|pulmonary arterial hypertension|\bpah\b", "I27.0"),
    (r"plucn\w* hipertenzij|pulmonary hypertension", "I27.2"),
    (r"idiopatsk\w* plucn\w* fibroz|idiopathic pulmonary fibrosis|\bipf\b", "J84.1"),
    (r"bronhiektazij|bronchiectasis", "J47"),
    (r"hronicn\w* opstruktivn\w* bolest\w* pluca|\bhobp\b|chronic obstructive|\bcopd\b", "J44"),
    (r"astm|asthma", "J45"),
    (r"cisticn\w* fibroz|cystic fibrosis", "E84"),
    (r"pneumonij|pneumonia", "J18"),
    (r"grip|influenza", "J11"),
    (r"respiratorn\w* insuficijencij|respiratory failure|respiratory insufficiency", "J96"),
    (r"atrijaln\w* fibrilacij|atrial fibrillation", "I48"),
    (r"srcan\w* insuficijencij|srcan\w* slabost|heart failure|cardiac failure", "I50"),
    (r"infarkt\w* miokard|myocardial infarction|acute coronary", "I21"),
    (r"koronarn\w*|coronary|aterosklerot\w* kardiovaskular|atheroscler", "I25"),
    (r"hipertenzij|hypertension", "I10"),
    (r"hiperholesterolemij|hypercholesterol|dislipidemij|dyslipid|hyperlipid", "E78"),
    (r"amiloidoz|amyloidosis", "E85"),
    (r"dijabet\w* tip\w* 1|type 1 diabetes|t1d", "E10"),
    (r"dijabet|diabetes", "E11"),
    (r"gojaznost|obesity|overweight", "E66"),
    (r"akromegalij|acromegaly", "E22.0"),
    (r"nedostat\w* gvozd|iron deficiency", "D50"),
    (r"anemij|anemia|anaemia", "D64"),
    (r"hemofilij|hemophilia|haemophilia", "D66"),
    (r"trombocitopen|thrombocytopenia", "D69.6"),
    (r"hronicn\w* bolest\w* bubreg|chronic kidney|\bckd\b|bubrezn\w* insuficijencij|renal insufficiency|renal failure", "N18"),
    (r"lupus nefrit|lupus nephritis", "M32"),
    (r"kozn\w* .*lupus|cutaneous lupus", "L93"),
    (r"lupus", "M32"),
    (r"sistemsk\w* skleroz|systemic sclerosis|scleroderma", "M34"),
    (r"reumatoidn\w* artritis|rheumatoid arthritis", "M05"),
    (r"psorijaticn\w* artritis|psoriatic arthritis", "L40.5"),
    (r"ankilozirajuc|ankylosing|aksijaln\w* spondiloartritis|axial spondyloarthritis", "M45"),
    (r"osteoporoz|osteoporosis", "M81"),
    (r"osteoartrit|osteoarthritis|artroz", "M19"),
    (r"giht|gout", "M10"),
    (r"psorijaz|psoriasis", "L40"),
    (r"atopijsk\w* dermatit|atopic dermatitis|eczema", "L20"),
    (r"hidradenit|hidradenitis", "L73.2"),
    (r"urtikarij|urticaria", "L50"),
    (r"kronov|crohn", "K50"),
    (r"ulcerozn\w* kolit|ulcerative colitis", "K51"),
    (r"ezofagit|gastroezofagealn|\bgerb\b|gerd|reflux", "K21"),
    (r"ciroz|cirrhosis", "K74"),
    (r"steatohepatit|nash|steatohepatitis|nonalcoholic fatty|mash", "K75.8"),
    (r"hepatitis c|hepatitis c|hcv", "B18.2"),
    (r"hepatitis b|hbv", "B18.1"),
    (r"\bhiv\b|virus\w* humane imunodeficijencij", "B20"),
    (r"sepsa|sepsis", "A41"),
    (r"mijasteni|miasteni|myasthenia", "G70.0"),
    (r"multipl\w* sistemsk\w* atrofij|multiple system atrophy", "G90.3"),
    (r"multipl\w* skleroz|multiple sclerosis", "G35"),
    (r"demijeliniz|demyelinating polyneuropathy|\bcidp\b", "G61.8"),
    (r"parkinson", "G20"),
    (r"alchajmer|alzheimer", "G30"),
    (r"epilep|seizure|lennox|dravet", "G40"),
    (r"migren|migraine", "G43"),
    (r"mozdan\w* udar|stroke|ishemijsk\w* mozd", "I63"),
    (r"s(h)?izofren|schizophren", "F20"),
    (r"bipolarn|bipolar", "F31"),
    (r"depres", "F32"),
    (r"autisticn|autism", "F84.0"),
    (r"anksioz|anxiety", "F41"),
    (r"menijer|meniere", "H81.0"),
    (r"makul\w* degeneracij|macular degeneration", "H35.3"),
    (r"glaukom|glaucoma", "H40"),
    (r"inkontinencij|incontinence|overactive bladder", "N39.4"),
    (r"benign\w* hiperplazij\w* prostat|benign prostatic", "N40"),
    (r"duchenne|dysenn", "G71.0"),
    (r"miozitis|myositis|dermatomiozit|dermatomyositis|myopathy", "M33"),
    (r"nasledn\w* angioedem|hereditary angioedema", "D84.1"),
    (r"venska tromboembolij|venous thromboembolism|\bvte\b|duboka venska tromboz|deep vein thrombosis", "I80"),
    (r"plucn\w* embolij|pulmonary embolism", "I26"),
    (r"pijelonefrit|pyelonephritis", "N10"),
    (r"infekcij\w* mokracn|urinary tract infection", "N39.0"),
    (r"akutn\w* ostecenj\w* bubreg|acute kidney injury", "N17"),
    (r"gose|gaucher", "E75.2"),
    (r"mijelofibroz|myelofibrosis", "D47.1"),
    (r"paroksizmaln\w* nocn\w* hemoglobinurij|paroxysmal nocturnal|\bpnh\b", "D59.5"),
    (r"stenoz\w* aort|aortic stenosis", "I35.0"),
    (r"aneurizm\w* abdominaln|abdominal aortic aneurysm", "I71.4"),
    (r"stenoz\w* karotid|carotid (artery )?stenosis", "I65.2"),
    (r"perikardit|pericarditis", "I30"),
    (r"turet|tourette", "F95.2"),
    (r"nedostat\w* hormona rasta|growth hormone deficiency", "E23.0"),
    (r"epidermoliz|epidermolysis bullosa", "Q81"),
    (r"distonij|dystonia", "G24"),
    (r"akne|acne", "L70"),
    (r"pemfigoid|pemphigoid", "L12"),
    (r"pemfigus|pemphigus", "L10"),
    (r"hiperparatireoid|hyperparathyroidism", "E21.1"),
    (r"hipotireoid|hypothyroid", "E03"),
    (r"hipertireoid|hyperthyroid|graves", "E05"),
    (r"nedostat\w* vitamina d|vitamin d deficiency", "E55"),
    (r"citomegalovirus|cytomegalovirus|\bcmv\b", "B25"),
    (r"mucnin\w* i povracanj|nausea and vomiting", "R11"),
    (r"fibromijalgij|fibromyalgia", "M79.7"),
    (r"demencij\w* lewy|lewy body", "G31.8"),
    (r"demencij|dementia", "F03"),
    (r"bradikardij|bradycardia", "R00.1"),
    (r"parodont|periodont|peri.?implant", "K05.3"),
    (r"bol u ledjima|low back pain", "M54.5"),
    (r"postoperativn\w* bol|post.?operative pain|pain, postoperative", "R52"),
    (r"hronicn\w* bol|chronic pain", "R52"),
    (r"karcinom|kancer|maligni tumor|cancer|neoplasm|carcinoma|malignan", "C80"),
]


def match_indication(*texts: str) -> str | None:
    for text in texts:
        t = norm(text)
        for pattern, code in INDICATIONS:
            if re.search(pattern, t):
                return code
    return None


# ------------------------------------------------------------------ phase
def match_phase(*texts: str) -> tuple[str | None, str | None]:
    """Returns (phase I–IV for filtering, label as written, e.g. '2/3'). The highest phase is used for filtering."""
    roman = {"1": "I", "2": "II", "3": "III", "4": "IV", "i": "I", "ii": "II", "iii": "III", "iv": "IV"}
    for text in texts:
        t = norm(text)
        m = re.search(r"faz\w* ([1-4]|iv|iii|ii|i)\b(?:[ab])?(?:/([1-4]|iv|iii|ii|i)\b)?", t) or \
            re.search(r"\b([1-4])\.? faz", t) or re.search(r"phase ([1-4]|iv|iii|ii|i)\b", t)
        if m:
            parts = [p for p in m.groups() if p]
            phases = [roman[p] for p in parts if p in roman]
            if phases:
                order = ["I", "II", "III", "IV"]
                return max(phases, key=order.index), "/".join(phases)
    return None, None
