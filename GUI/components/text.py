# "mum's egg rice" -> "Mum's Egg Rice". str.title() would give "Mum'S Egg Rice"
def title_case(text):
    return " ".join(word[:1].upper() + word[1:] for word in str(text).split(" "))
