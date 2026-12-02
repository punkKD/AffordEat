# Common ingredient words, used by IOManager's get_ingredients() in io_manager.py to spot typos and
# random input such as "abc". Words are in singular form ("egg", not "eggs"), because
# IOManager's is_known_ingredient also tries a word without its last 1 or 2 letters. Plurals that change
# more than that ("berries", "leaves") are listed in full.
# An ingredient is recognised if ANY of its words is in this list, so "chicken breast",
# "jasmine rice" and "extra virgin olive oil" are all recognised.
# The list cannot cover everything, so anything not recognised is only questioned, not rejected.
KNOWN_INGREDIENT_WORDS = {
    # rice, noodles, bread and other staples
    "rice", "noodle", "pasta", "spaghetti", "macaroni", "bread", "flour", "oat", "cereal",
    "quinoa", "barley", "vermicelli", "beehoon", "mee", "udon", "ramen", "soba", "tortilla",
    "wrap", "bun", "cracker", "biscuit", "roti", "prata", "naan", "chapati", "pau", "dough",
    "pastry", "pizza", "dumpling", "wonton", "gyoza", "couscous", "porridge", "congee",

    # meat, seafood, eggs and other protein
    "egg", "chicken", "beef", "pork", "lamb", "mutton", "duck", "turkey", "meat", "mince",
    "fish", "salmon", "tuna", "cod", "sardine", "mackerel", "anchovy", "anchovies", "prawn",
    "shrimp",
    "crab", "squid", "sotong", "clam", "mussel", "scallop", "lobster", "oyster", "seafood",
    "tofu", "tempeh", "beancurd", "tauhu", "taupok", "sausage", "bacon", "ham", "steak",
    "fillet", "rib", "wing", "thigh", "drumstick", "breast", "liver", "fishball", "fishcake",
    "meatball", "nugget", "patty", "cutlet", "otah",

    # dairy
    "milk", "cheese", "butter", "yogurt", "yoghurt", "cream", "ghee", "margarine",

    # vegetables, beans and lentils
    "vegetable", "onion", "garlic", "ginger", "shallot", "scallion", "leek", "tomato",
    "potato", "carrot", "cabbage", "lettuce", "spinach", "kale", "broccoli", "cauliflower",
    "cucumber", "eggplant", "brinjal", "aubergine", "capsicum", "chilli", "chili", "corn",
    "pea", "bean", "beansprout", "sprout", "taugeh", "mushroom", "pumpkin", "squash",
    "zucchini", "celery", "radish", "daikon", "turnip", "beetroot", "okra", "ladyfinger",
    "kangkong", "kailan", "choy", "chye", "asparagus", "lotus", "yam", "taro", "bamboo",
    "seaweed", "kelp", "nori", "edamame", "lentil", "chickpea", "dhal", "dal", "salad",

    # fruit
    "fruit", "apple", "banana", "orange", "lemon", "lime", "mango", "pineapple", "papaya",
    "watermelon", "melon", "grape", "strawberry", "strawberries", "blueberry", "blueberries",
    "berry", "berries", "pear", "peach",
    "plum", "kiwi", "avocado", "coconut", "durian", "lychee", "longan", "guava", "pomelo",
    "date", "raisin", "cranberry", "cranberries", "cherry", "cherries", "fig", "calamansi",
    "tamarind", "dragonfruit",

    # herbs, spices and seasoning
    "salt", "sugar", "pepper", "cinnamon", "cumin", "coriander", "cilantro", "parsley",
    "basil", "mint", "thyme", "rosemary", "oregano", "turmeric", "paprika", "curry",
    "masala", "cardamom", "clove", "anise", "nutmeg", "saffron", "lemongrass", "pandan",
    "galangal", "sesame", "vanilla", "spice", "herb", "seasoning", "powder", "leaf", "leaves",

    # oils, sauces and condiments
    "oil", "sauce", "soy", "soya", "vinegar", "ketchup", "mayonnaise", "mayo", "mustard",
    "honey", "jam", "syrup", "paste", "sambal", "belacan", "miso", "kimchi", "stock",
    "broth", "gravy", "dressing", "mirin", "sake", "wine", "hoisin", "teriyaki", "wasabi",
    "sriracha", "olive", "lard", "kaya",

    # nuts, seeds, baking and drinks
    "peanut", "almond", "cashew", "walnut", "pistachio", "hazelnut", "nut", "seed", "chia",
    "yeast", "cornstarch", "starch", "cornflour", "breadcrumb", "chocolate", "cocoa",
    "gelatin", "jelly", "tea", "coffee", "milo", "juice", "water",
}
