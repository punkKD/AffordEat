from fastapi import FastAPI
from fastapi.responses import JSONResponse
from pydantic import BaseModel, Field

from Accounts import households, session
from Accounts.account_store import MAX_NAME

# "Household" on the phone: who you are, who you share with, and joining or leaving.
# Each person has their own login link (no passwords); the household shares the
# pantry, My Kitchen, recipes and meal plans (see Accounts/session.py)


class NameBody(BaseModel):
    name: str = Field(min_length=1, max_length=MAX_NAME)


class PersonBody(BaseModel):
    name: str = Field(min_length=1, max_length=MAX_NAME)
    join: bool = True            # straight into your household


class JoinBody(BaseModel):
    code: str = Field(min_length=1, max_length=20)
    bring_recipes: bool = False


def login_path(person) -> str:
    return f"/login?token={person.token}"


def add_account_routes(app: FastAPI, context, locked, cookie: str):
    accounts = context.account_store
    recipes = context.recipe_store
    profiles = context.profile_store

    def me():
        return accounts.person(session.user_id())

    def household_json():
        person = me()
        household = accounts.household(person.household)
        members = []
        for member in accounts.members(household.id):
            profile = profiles.load(member.id, household.id)
            members.append({
                "id": member.id, "name": member.name, "me": member.id == person.id,
                "allergies": [] if profile is None else profile.allergies,
                "custom_allergies": [] if profile is None else
                [r.name for r in profile.custom_restrictions if r.kind == "allergy"],
                "own_space": member.personal_household == household.id,
            })
        return {
            "me": {"id": person.id, "name": person.name, "login_path": login_path(person)},
            "household": {"id": household.id, "name": household.name,
                          "invite_code": household.invite_code,
                          "own_space": household.id == person.personal_household,
                          "members": members},
        }

    @app.get("/api/household")
    @locked
    def household():
        return household_json()

    @app.put("/api/me")
    @locked
    def rename_me(body: NameBody):
        accounts.rename_person(session.user_id(), body.name)
        return household_json()

    # a new login link for this person; this phone switches to it straight away
    @app.post("/api/me/new-link")
    @locked
    def new_link():
        person = accounts.new_login(session.user_id())
        response = JSONResponse(household_json())
        response.set_cookie(cookie, person.token, max_age=365 * 24 * 3600,
                            httponly=True, samesite="lax")
        return response

    @app.put("/api/household")
    @locked
    def rename_household(body: NameBody):
        accounts.rename_household(session.household_id(), body.name)
        return household_json()

    @app.post("/api/household/invite-code")
    @locked
    def new_invite_code():
        accounts.new_invite_code(session.household_id())
        return household_json()

    # someone new: their own login link, and (usually) straight into this household
    @app.post("/api/household/people")
    @locked
    def add_person(body: PersonBody):
        person = accounts.add_person(body.name)
        if body.join:
            accounts.join(person.id, accounts.household(session.household_id()).invite_code)
        return {"name": person.name, "login_path": login_path(person),
                **household_json()}

    # a member's login link again, e.g. to send it to their new phone
    @app.get("/api/household/members/{user_id}/link")
    @locked
    def member_link(user_id: int):
        person = accounts.person(user_id)
        if person.household != session.household_id():
            raise LookupError("That person isn't in your household.")
        return {"name": person.name, "login_path": login_path(person)}

    @app.post("/api/household/join")
    @locked
    def join(body: JoinBody):
        copied = households.join(accounts, recipes, session.user_id(), body.code,
                                 bring_recipes=body.bring_recipes)
        return {"message": households.recipes_message(copied), **after_move()}

    @app.post("/api/household/leave")
    @locked
    def leave():
        copied = households.leave(accounts, recipes, session.user_id())
        return {"message": households.recipes_message(copied, "you wrote came with you"),
                **after_move()}

    @app.post("/api/household/members/{user_id}/remove")
    @locked
    def remove(user_id: int):
        households.remove(accounts, recipes, session.user_id(), user_id)
        return household_json()

    # this request still acts for the old household: answer for the new one
    def after_move():
        with session.acting_as(accounts.who(session.user_id())):
            return household_json()

    return household_json
