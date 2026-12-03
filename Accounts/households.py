# joining and leaving a household, with what happens to recipes, shared by the desktop
# app and the phone server. The pantry and the kitchen always stay with the household.
#   join:  with bring_recipes, the recipes from your current space are copied in
#          (from your own space: all of them; from another household: the ones you wrote)
#   leave: back to your own space as you left it, with a copy of the recipes you wrote
#          in the household


def join(accounts, recipes, user_id, code, *, bring_recipes=False) -> int:
    person = accounts.person(user_id)
    old, new = accounts.join(user_id, code)
    if not bring_recipes:
        return 0
    author = None if old == person.personal_household else user_id
    return recipes.copy_own(old, new, author_id=author, user_id=user_id)


def leave(accounts, recipes, user_id) -> int:
    old, personal = accounts.leave(user_id)
    return recipes.copy_own(old, personal, author_id=user_id, user_id=user_id)


# another member sends someone back to their own space; they keep their recipes too
def remove(accounts, recipes, by_user, user_id) -> int:
    old, personal = accounts.remove_member(by_user, user_id)
    return recipes.copy_own(old, personal, author_id=user_id, user_id=user_id)


# "1 recipe came with you" / "" for none
def recipes_message(count, verb="came with you") -> str:
    if not count:
        return ""
    return f"{count} recipe{'s' if count != 1 else ''} {verb}."
