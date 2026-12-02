import re
from dataclasses import dataclass


# one food allergy the app knows about: what to call it, a plain explanation, the words
# people type to find it, and the foods (including hidden sources) that contain it.
# The same entry drives the search box, the explanation shown to the user and
# AllergyRule, so what the user reads is exactly what gets filtered
@dataclass(frozen=True)
class Allergen:
    key: str                     # saved in the profile, e.g. "crustaceans"
    name: str                    # shown to the user, e.g. "Crustaceans (shellfish)"
    summary: str                 # one sentence on what it is
    search_terms: tuple          # what people type to find it
    examples: tuple              # main foods to avoid, shown to the user
    hidden_sources: tuple        # less obvious foods that contain it, shown to the user
    avoid_words: tuple           # words that mark an ingredient as unsafe (AllergyRule)
    exceptions: tuple = ()       # phrases that look unsafe but are not, e.g. "coconut milk"


ALLERGENS = (
    Allergen(
        key="peanuts",
        name="Peanuts",
        summary="Peanuts are legumes, not nuts. Even small amounts in sauces or oil can "
                "cause a serious reaction.",
        search_terms=("peanut", "peanuts", "groundnut", "groundnuts", "satay", "kacang"),
        examples=("peanuts", "peanut butter", "peanut oil"),
        hidden_sources=("satay sauce", "rojak", "gado-gado", "kueh with crushed peanuts",
                        "some chilli crisps and curry pastes"),
        avoid_words=("peanut", "groundnut", "satay", "kacang", "rojak", "gado gado", "pecel",
                     "ang ku kueh"),
    ),
    Allergen(
        key="tree_nuts",
        name="Tree nuts",
        summary="Nuts that grow on trees. People allergic to one are usually told to "
                "avoid them all.",
        search_terms=("nut", "nuts", "tree nut", "tree nuts", "almond", "cashew", "walnut",
                      "pecan", "hazelnut", "pistachio", "macadamia", "candlenut"),
        examples=("almonds", "cashews", "walnuts", "pecans", "hazelnuts", "pistachios",
                  "macadamias"),
        hidden_sources=("pesto", "marzipan", "nougat", "praline", "nut milks and spreads",
                        "korma and some curries", "candlenut (buah keras) in rempah"),
        avoid_words=("almond", "cashew", "walnut", "pecan", "hazelnut", "pistachio",
                     "macadamia", "brazil nut", "pine nut", "candlenut", "buah keras", "nut",
                     "pesto", "marzipan", "nougat", "praline", "nutella", "korma"),
        exceptions=("coconut", "coconuts", "nutmeg", "butternut squash", "water chestnut",
                    "water chestnuts", "doughnut", "doughnuts"),
    ),
    Allergen(
        key="crustaceans",
        name="Crustaceans (shellfish)",
        summary="Shellfish with a hard shell and legs, such as prawns and crabs. Reactions "
                "are often severe, and cooking does not make them safe.",
        search_terms=("shellfish", "crustacean", "crustaceans", "prawn", "prawns", "shrimp",
                      "shrimps", "crab", "crabs", "lobster", "crayfish", "langoustine",
                      "hae bee", "belacan"),
        examples=("prawns", "shrimp", "crab", "lobster", "crayfish"),
        hidden_sources=("dried shrimp (hae bee)", "shrimp paste (belacan)", "prawn crackers",
                        "XO sauce", "laksa and prawn noodle broth", "chilli crab sauce"),
        avoid_words=("prawn", "shrimp", "crab", "lobster", "crayfish", "langoustine", "scampi",
                     "hae bee", "har cheong", "belacan", "cincalok", "xo sauce", "laksa",
                     "hae mee", "crustacean", "shellfish"),
    ),
    Allergen(
        key="molluscs",
        name="Molluscs (shellfish)",
        summary="Soft-bodied shellfish such as squid, clams and oysters. Some people react "
                "to these but not to prawns or crabs, and some to both.",
        search_terms=("shellfish", "mollusc", "molluscs", "mollusk", "mollusks", "squid",
                      "sotong", "octopus", "clam", "clams", "oyster", "oysters", "mussel",
                      "mussels", "scallop", "scallops", "cockle", "cockles", "lala",
                      "abalone"),
        examples=("squid (sotong)", "octopus", "clams (lala)", "oysters", "mussels",
                  "scallops", "cockles"),
        hidden_sources=("oyster sauce, used in many stir-fries", "char kway teow (cockles)",
                        "XO sauce", "abalone sauce"),
        avoid_words=("squid", "sotong", "octopus", "clam", "lala", "oyster", "mussel",
                     "scallop", "cockle", "cuttlefish", "abalone", "escargot", "snail",
                     "xo sauce", "mollusc", "shellfish"),
    ),
    Allergen(
        key="fish",
        name="Fish",
        summary="Fin fish such as salmon, tuna and anchovies. Being allergic to one fish "
                "often means reacting to others.",
        search_terms=("fish", "salmon", "tuna", "cod", "anchovy", "anchovies", "ikan bilis",
                      "sardine", "tilapia", "mackerel", "fish sauce"),
        examples=("salmon", "tuna", "cod", "mackerel", "tilapia", "sardines",
                  "anchovies (ikan bilis)"),
        hidden_sources=("fish sauce", "ikan bilis stock", "Worcestershire sauce",
                        "dashi (bonito)", "otah", "fish balls and fish cake",
                        "Caesar dressing"),
        avoid_words=("fish", "salmon", "tuna", "cod", "mackerel", "anchovy", "anchovies",
                     "ikan bilis", "sardine", "tilapia", "snapper", "seabass", "sea bass",
                     "pomfret", "batang", "fishball", "fish ball", "fish cake", "otah",
                     "bonito", "dashi", "worcestershire", "caesar dressing"),
    ),
    Allergen(
        key="milk",
        name="Milk (dairy)",
        summary="Cow's milk and foods made from it. Lactose intolerance is different, "
                "but avoiding the same foods helps with both.",
        search_terms=("milk", "dairy", "lactose", "cheese", "butter", "cream", "yogurt",
                      "yoghurt", "ghee", "whey"),
        examples=("milk", "cheese", "butter", "cream", "yogurt", "ghee", "paneer"),
        hidden_sources=("condensed and evaporated milk (in teh and kopi)", "whey and casein",
                        "creamy sauces and soups", "many cakes and biscuits"),
        avoid_words=("milk", "cheese", "butter", "cream", "yogurt", "yoghurt", "ghee",
                     "paneer", "whey", "casein", "creamer", "dairy"),
        exceptions=("coconut milk", "coconut cream", "almond milk", "oat milk", "soy milk",
                    "soya milk", "rice milk", "peanut butter", "cocoa butter", "shea butter",
                    "apple butter", "dairy free", "dairy-free"),
    ),
    Allergen(
        key="eggs",
        name="Eggs",
        summary="Chicken eggs and foods made with them. Eggs are often hidden in sauces, "
                "batters and desserts.",
        search_terms=("egg", "eggs", "mayonnaise", "mayo", "kaya"),
        examples=("eggs", "egg noodles", "omelette"),
        hidden_sources=("mayonnaise", "kaya", "custard", "meringue", "fried batters",
                        "many cakes and breads"),
        avoid_words=("egg", "mayonnaise", "mayo", "kaya", "custard", "meringue", "aioli",
                     "omelette", "omelet"),
        exceptions=("eggplant", "eggplants", "egg free", "egg-free", "eggless"),
    ),
    Allergen(
        key="soy",
        name="Soy",
        summary="Soybeans and foods made from them, which are common in Asian cooking.",
        search_terms=("soy", "soya", "soybean", "soybeans", "tofu", "tempeh", "edamame",
                      "miso", "beancurd"),
        examples=("tofu", "tempeh", "edamame", "soy milk", "beancurd (tau kwa, tau pok)"),
        hidden_sources=("soy sauce", "kicap manis", "miso", "taucheo (fermented soybean paste)",
                        "soy lecithin in chocolate and bread"),
        avoid_words=("soy", "soya", "soybean", "tofu", "tempeh", "edamame", "miso", "beancurd",
                     "bean curd", "tau kwa", "tau pok", "taukwa", "taupok", "tau hu", "yuba",
                     "taucheo", "tau cheo", "kicap"),
    ),
    Allergen(
        key="gluten",
        name="Gluten (wheat, barley, rye)",
        summary="A protein in wheat, barley and rye. Avoid it for coeliac disease or a "
                "wheat allergy.",
        search_terms=("gluten", "wheat", "coeliac", "celiac", "flour", "bread", "barley",
                      "rye"),
        examples=("bread", "pasta", "wheat noodles", "flour", "couscous", "barley", "rye"),
        hidden_sources=("soy sauce and oyster sauce", "dumpling and wanton skins", "beer and malt",
                        "batter and breadcrumbs", "seitan (mock meat)"),
        avoid_words=("wheat", "flour", "bread", "pasta", "noodle", "spaghetti", "macaroni",
                     "couscous", "semolina", "barley", "rye", "bun", "wanton", "wonton",
                     "dumpling", "soy sauce", "oyster sauce", "seitan", "malt", "beer",
                     "breadcrumb", "gluten"),
        exceptions=("rice noodle", "rice noodles", "rice flour", "glass noodles",
                    "tapioca flour", "corn flour", "cornflour", "rice vermicelli", "buckwheat",
                    "gluten free", "gluten-free"),
    ),
    Allergen(
        key="sesame",
        name="Sesame",
        summary="Sesame seeds and sesame oil, which are used widely in Asian and Middle "
                "Eastern food.",
        search_terms=("sesame", "tahini", "hummus"),
        examples=("sesame seeds", "sesame oil", "tahini"),
        hidden_sources=("hummus", "seeded buns and breads", "some dressings and marinades"),
        avoid_words=("sesame", "tahini", "hummus"),
    ),
    Allergen(
        key="mustard",
        name="Mustard",
        summary="Mustard seeds, powder and sauce.",
        search_terms=("mustard",),
        examples=("mustard", "mustard seeds"),
        hidden_sources=("salad dressings", "some curries and pickles", "mayonnaise-based sauces"),
        avoid_words=("mustard",),
    ),
    Allergen(
        key="celery",
        name="Celery",
        summary="Celery stalks, leaves, seeds and celeriac.",
        search_terms=("celery", "celeriac"),
        examples=("celery", "celeriac", "celery salt"),
        hidden_sources=("stock cubes", "soups and stews"),
        avoid_words=("celery", "celeriac"),
    ),
    Allergen(
        key="sulphites",
        name="Sulphites",
        summary="Preservatives that can trigger reactions, especially in people with asthma.",
        search_terms=("sulphite", "sulphites", "sulfite", "sulfites", "sulphur dioxide"),
        examples=("dried fruit", "wine"),
        hidden_sources=("raisins and dried apricots", "some pickles and sausages",
                        "bottled lime and lemon juice"),
        avoid_words=("sulphite", "sulfite", "wine", "raisin", "sultana", "dried apricot",
                     "dried fruit"),
    ),
)

_BY_KEY = {allergen.key: allergen for allergen in ALLERGENS}

# shown as quick-add buttons and in the search box's placeholder
COMMON_KEYS = ("peanuts", "tree_nuts", "crustaceans", "fish", "milk", "eggs", "soy", "gluten")


def normalise(text) -> str:
    return " ".join(re.sub(r"[^\w']+|_", " ", str(text).lower()).split())


def get(key):
    return _BY_KEY.get(key)


# the catalogue entries a saved allergy stands for: by key ("crustaceans"), name, or a
# search term ("prawns"). "shellfish" means both crustaceans and molluscs.
# An empty list means the app doesn't know it, so it is matched by its own name
def resolve(term) -> list[Allergen]:
    term = normalise(term)
    if not term:
        return []
    if term.replace(" ", "_") in _BY_KEY:
        return [_BY_KEY[term.replace(" ", "_")]]
    return [allergen for allergen in ALLERGENS
            if term == normalise(allergen.name) or term in allergen.search_terms]


# entries matching what the user has typed so far, best matches first, for the search box
def search(text, limit=6) -> list[Allergen]:
    text = normalise(text)
    if not text:
        return []

    def rank(allergen):
        names = (normalise(allergen.name),) + allergen.search_terms
        if any(name == text for name in names):
            return 0
        if any(name.startswith(text) for name in names):
            return 1
        if any(text in name for name in names + allergen.examples):
            return 2
        # hidden sources only once a few letters are typed, so "pra" doesn't find "praline"
        if len(text) >= 4 and any(text in source for source in allergen.hidden_sources):
            return 3
        return None

    ranked = [(rank(allergen), index, allergen) for index, allergen in enumerate(ALLERGENS)]
    return [allergen for score, _, allergen in sorted(
        (item for item in ranked if item[0] is not None), key=lambda item: item[:2])][:limit]
