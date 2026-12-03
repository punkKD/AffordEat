import json
import os
import sys
import tempfile
import unittest

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from Meals.meal import Meal
from Prices.price_estimate import PriceEstimator
from Prices.price_store import PriceStore
from Recipes.recipe_import import (RecipeImporter, combine_images, fetch_page,
                                   find_recipe_data, iso_minutes, read_ingredient_line,
                                   split_text, youtube_url)
from Recipes.recipe_store import RecipeStore

PAGE = """<html><head><title>x</title>
<script type="application/ld+json">{"@context": "https://schema.org", "@graph": [
 {"@type": "WebPage", "name": "Blog"},
 {"@type": ["Recipe"], "name": "Garlic Butter Chicken &amp; Rice",
  "recipeYield": ["2", "2 servings"], "prepTime": "PT10M", "cookTime": "PT20M",
  "recipeIngredient": ["300 g chicken thigh, boneless", "3 cloves garlic, minced",
                       "1 tbsp butter", "Salt to taste"],
  "recipeInstructions": [{"@type": "HowToSection", "name": "Cook", "itemListElement": [
      {"@type": "HowToStep", "text": "Season the chicken."},
      {"@type": "HowToStep", "text": "Fry it in a <b>frying pan</b> for 12 minutes."}]},
    "Serve with rice from the rice cooker."]}]}
</script></head><body>...</body></html>"""

TEXT = """🍗 Easy Garlic Chicken 🍗
Serves 2 | Total time: 25 mins

Ingredients:
- 300g chicken thigh
- 2-3 cloves garlic, minced
- 1 lb potatoes
- Salt and pepper to taste

Method:
1. Season the chicken with salt and pepper.
2. Heat oil in a wok and fry the chicken for 6 minutes each side.
"""


def meal(name, *ingredients):
    return Meal.from_dict({"name": name, "ingredients": [
        {"name": n, "product": p, "estimated_price_sgd": price} for n, p, price in ingredients]})


class ReadingTests(unittest.TestCase):
    def test_ingredient_lines(self):
        row = read_ingredient_line("2 stalks spring onions, chopped")
        self.assertEqual((row["name"], row["amount"], row["unit"]), ("spring onions", "2", "pcs"))
        self.assertIn("stalks", row["check"])
        self.assertEqual(read_ingredient_line("1½ cups jasmine rice")["amount"], "1½")
        row = read_ingredient_line("200g (7 oz) chicken thigh, boneless")
        self.assertEqual((row["name"], row["amount"], row["unit"], row["check"]),
                         ("chicken thigh", "200", "g", ""))
        row = read_ingredient_line("1 lb pork belly")
        self.assertEqual((row["amount"], row["unit"]), ("454", "g"))
        self.assertIn("converted", row["check"])
        row = read_ingredient_line("Salt to taste")
        self.assertEqual((row["name"], row["amount"], row["agar_agar"], row["check"]),
                         ("salt", "", True, ""))
        self.assertIn("range", read_ingredient_line("2-3 cloves garlic")["check"])
        self.assertEqual(read_ingredient_line("a pinch of salt")["unit"], "pinch")
        self.assertEqual(read_ingredient_line("▢ 1 tbsp. light soy sauce")["name"],
                         "light soy sauce")

    def test_text_with_headings(self):
        name, lines, steps, servings, minutes = split_text(TEXT)
        self.assertEqual(name, "Easy Garlic Chicken")
        self.assertEqual(len(lines), 4)
        self.assertEqual(steps[0], "Season the chicken with salt and pepper.")
        self.assertEqual((servings, minutes), (2, 25))

    def test_a_caption_without_headings(self):
        name, lines, steps, _s, _m = split_text(
            "Chicken rice hack!! 🤤\n2 chicken thighs\n1 cup rice\n"
            "1. Wash the rice and put it in the rice cooker with the chicken on top\n"
            "2. Cook as normal and shred the chicken before serving")
        self.assertEqual(name, "Chicken rice hack!!")
        self.assertEqual(len(lines), 2)
        self.assertEqual(len(steps), 2)

    def test_website_recipe_data(self):
        data = find_recipe_data(PAGE)
        self.assertEqual(data["name"], "Garlic Butter Chicken &amp; Rice")
        self.assertEqual(iso_minutes("PT1H30M"), 90)
        result = RecipeImporter(fetch=lambda url: PAGE).read(url="https://example.com/r")
        draft = result.draft
        self.assertEqual(draft["name"], "Garlic Butter Chicken & Rice")
        self.assertEqual((draft["servings"], draft["total_minutes"]), (2, 30))
        self.assertEqual([r["name"] for r in draft["ingredients"]],
                         ["chicken thigh", "garlic", "butter", "salt"])
        self.assertEqual(draft["steps"][1], "Fry it in a frying pan for 12 minutes.")
        self.assertEqual(draft["equipment"], ["rice cooker", "frying pan"])
        self.assertEqual(draft["notes"], "Source: https://example.com/r")

    def test_a_page_without_recipe_data_is_read_as_text(self):
        page = "<html><body><h1>Easy Garlic Chicken</h1>" + "".join(
            f"<p>{line}</p>" for line in TEXT.splitlines()[2:]) + "</body></html>"
        draft = RecipeImporter(fetch=lambda url: page).read(url="https://example.com").draft
        self.assertEqual(len(draft["ingredients"]), 4)
        self.assertIn("It has chilli: check the spice level.", RecipeImporter().read(
            text="Ingredients\n1 chilli\nMethod\nChop the chilli and fry it").draft["checks"])

    def test_nothing_found_offers_ai_only_when_set_up(self):
        result = RecipeImporter().read(text="Just a nice day out")
        self.assertIsNone(result.draft)
        self.assertFalse(result.can_use_ai)
        self.assertTrue(RecipeImporter(ask_ai=lambda p: "").read(text="hello").can_use_ai)

    def test_links_that_are_refused(self):
        for url, words in (("ftp://example.com", "web link"),
                           ("https://www.youtube.com/watch?v=dQw4w9WgXcQ", "Watch the video"),
                           ("https://vm.tiktok.com/abc", "caption"),
                           ("http://localhost:8000/", "public"),
                           ("http://192.168.1.234:3000/", "public")):
            with self.assertRaisesRegex(ValueError, words):
                fetch_page(url)


class AITests(unittest.TestCase):
    def test_read_with_ai(self):
        asked = []

        def ai(prompt):
            asked.append(prompt)
            return json.dumps({"name": "Kaya Toast", "servings": 1, "total_minutes": 10,
                               "ingredients": [{"line": "2 slices bread", "name": "bread",
                                                "quantity": 2, "unit": "slices"},
                                               {"name": "kaya", "quantity": None, "unit": ""}],
                               "steps": ["Toast the bread.", "Spread the kaya."],
                               "equipment": ["toaster"]})

        draft = RecipeImporter(ask_ai=ai).read_with_ai(text="kaya toast video caption").draft
        self.assertEqual(len(asked), 1)
        self.assertEqual(draft["name"], "Kaya Toast")
        self.assertEqual([(r["name"], r["amount"], r["unit"]) for r in draft["ingredients"]],
                         [("bread", "2", "slices"), ("kaya", "", "")])
        self.assertEqual(draft["equipment"], ["toaster"])
        nothing = RecipeImporter(ask_ai=lambda p: '{"error": "no recipe"}')
        self.assertIsNone(nothing.read_with_ai(text="hello").draft)

    def test_ai_prices_keep_known_and_typed_prices(self):
        def ai(prompt):
            names = [item["name"] for item in json.loads(prompt.split("Ingredients:")[1])]
            self.assertEqual(names, ["pork belly", "xanthan gum"])
            return json.dumps({"prices": [
                {"name": "pork belly", "product": "FairPrice Pork Belly",
                 "estimated_price_sgd": 6.5},
                {"name": "xanthan gum", "product": "?", "estimated_price_sgd": 0}]})

        rows = [{"name": "garlic", "price": "1.00", "price_basis": "same"},
                {"name": "salt", "price": "0.80", "price_basis": "typed"},
                {"name": "pork belly", "price": "2.20", "price_basis": "typical"},
                {"name": "xanthan gum", "price": "", "price_basis": ""}]
        rows = RecipeImporter(ask_ai=ai).ai_prices(rows)
        self.assertEqual([r["price"] for r in rows], ["1.00", "0.80", "6.50", ""])
        self.assertEqual(rows[2]["product"], "FairPrice Pork Belly")


class PriceEstimateTests(unittest.TestCase):
    def test_from_your_prices_to_very_rough(self):
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        db = os.path.join(folder.name, "p")
        recipes, prices = RecipeStore(db), PriceStore(db)
        recipes.record([
            meal("A", ("chicken breast", "FP Chicken Breast", 5.0), ("garlic", "FP Garlic", 1.0)),
            meal("B", ("chicken wing", "FP Wings", 7.0), ("garlic", "FP Garlic", 1.5)),
            meal("C", ("rice", "FP Rice", 3.0), ("eggs", "FP Eggs", 2.0))])
        prices.report("eggs", "Pasar Eggs", 2.6, "FairPrice", "in_store")
        estimator = PriceEstimator(recipes, prices)
        self.assertEqual(estimator.guess("Eggs").basis, "yours")
        garlic = estimator.guess("garlic")
        self.assertEqual((garlic.basis, garlic.low, garlic.high, garlic.product),
                         ("same", 1.0, 1.5, "FP Garlic"))
        thigh = estimator.guess("chicken thigh")
        self.assertEqual((thigh.basis, thigh.low, thigh.high), ("similar", 5.0, 7.0))
        self.assertIn("similar items", thigh.note())
        self.assertEqual(estimator.guess("xanthan gum").basis, "typical")
        rows = estimator.fill([{"name": "garlic", "price": ""}, {"name": "rice", "price": "9"}])
        self.assertEqual((rows[0]["price"], rows[0]["product"]), ("1.25", "FP Garlic"))
        self.assertEqual(rows[1]["price"], "9")                    # typed: kept
        self.assertIsNone(PriceEstimator(RecipeStore(db + "x")).guess("garlic"))


def picture(width, height, colour="red", kind="PNG"):
    import io
    from PIL import Image
    buffer = io.BytesIO()
    Image.new("RGB", (width, height), colour).save(buffer, kind)
    return buffer.getvalue()


class FakeVision:
    def __init__(self, reply, fail=False):
        self.reply, self.fail, self.calls, self.model_name = reply, fail, [], "fake"

    def analyse_image(self, image_bytes, mime_type, prompt):
        self.calls.append((image_bytes, mime_type, prompt))
        if self.fail:
            raise RuntimeError("busy")
        return self.reply


class ScreenshotTests(unittest.TestCase):
    def test_screenshots_become_one_picture(self):
        import io
        from PIL import Image
        three = combine_images([picture(500, 1000)] * 3)
        with Image.open(io.BytesIO(three)) as sheet:
            self.assertEqual(sheet.size, (500 * 3 + 32, 1000))
        four = combine_images([picture(500, 1000)] * 4)
        with Image.open(io.BytesIO(four)) as sheet:
            self.assertEqual(sheet.size, (1532, 2016))          # 3 + 1, in two rows
        with self.assertRaisesRegex(ValueError, "picture"):
            combine_images([b"not a picture"])
        with self.assertRaisesRegex(ValueError, "at least one"):
            combine_images([])

    def test_read_with_one_ai_call(self):
        reply = json.dumps({"name": "Mee Goreng", "servings": 2,
                            "ingredients": [{"line": "200g yellow noodles",
                                             "name": "yellow noodles", "quantity": 200,
                                             "unit": "g"}],
                            "steps": ["Fry the noodles in a wok."]})
        broken, good = FakeVision("", fail=True), FakeVision(reply)
        importer = RecipeImporter(vision=[broken, good])
        self.assertTrue(importer.images_available)
        draft = importer.read_images([picture(400, 800), picture(400, 800, "blue")]).draft
        self.assertEqual(len(good.calls), 1)                    # both screenshots, one call
        self.assertEqual(good.calls[0][1], "image/jpeg")
        self.assertEqual(draft["name"], "Mee Goreng")
        self.assertIn("screenshots", draft["checks"][0])
        self.assertEqual(draft["equipment"], ["wok"])
        nothing = RecipeImporter(vision=[FakeVision('{"error": "no recipe"}')])
        self.assertIsNone(nothing.read_images([picture(10, 10)]).draft)
        with self.assertRaisesRegex(ValueError, "image AI"):
            RecipeImporter().read_images([picture(10, 10)])
        from AI.ai_provider_error import AIProviderError
        with self.assertRaisesRegex(AIProviderError, "busy"):
            RecipeImporter(vision=[FakeVision("", fail=True)]).read_images([picture(10, 10)])

    def test_the_desktop_screenshots_tab(self):
        os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
        from PySide6.QtWidgets import QApplication
        from GUI.dialogs.import_recipe_dialog import ImportRecipeDialog
        QApplication.instance() or QApplication([])
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        path = os.path.join(folder.name, "shot.png")
        with open(path, "wb") as file:
            file.write(picture(300, 600))
        dialog = ImportRecipeDialog(RecipeImporter(vision=[FakeVision("{}")]))
        dialog._show(2)
        self.assertFalse(dialog.read_button.isEnabled())
        dialog._set_shots([path, path])
        self.assertEqual(dialog.read_button.text(), "Read 2 screenshots with AI · 1 AI call")
        self.assertTrue(dialog.read_button.isEnabled())
        dialog._show(0)
        self.assertEqual(dialog.read_button.text(), "Read recipe · no AI")
        unavailable = ImportRecipeDialog(RecipeImporter())
        unavailable._show(2)
        self.assertFalse(unavailable.choose_button.isEnabled())


class FakeVideo:
    def __init__(self, reply):
        self.reply, self.calls = reply, []

    def read(self, url, prompt):
        self.calls.append((url, prompt))
        return self.reply


class VideoTests(unittest.TestCase):
    def test_youtube_links(self):
        plain = "https://www.youtube.com/watch?v=dQw4w9WgXcQ"
        for link in ("https://youtu.be/dQw4w9WgXcQ?si=abc", "youtube.com/shorts/dQw4w9WgXcQ",
                     "https://m.youtube.com/watch?v=dQw4w9WgXcQ&t=42", plain):
            self.assertEqual(youtube_url(link), plain)
        for link in ("https://www.youtube.com/@chef", "https://example.com/watch?v=dQw4w9WgXcQ",
                     "https://youtu.be/short", ""):
            self.assertIsNone(youtube_url(link))

    def test_gemini_watches_the_video(self):
        video = FakeVideo(json.dumps({
            "name": "Hainanese Chicken Rice", "servings": 2,
            "ingredients": [{"line": "a whole chicken", "name": "whole chicken",
                             "quantity": 1, "unit": "pcs"},
                            {"line": "some pandan leaves", "name": "pandan leaves",
                             "quantity": None, "unit": ""}],
            "steps": ["Poach the chicken.", "Cook the rice in the rice cooker."]}))
        importer = RecipeImporter(video=video)
        self.assertTrue(importer.video_available)
        draft = importer.read_video("https://youtu.be/dQw4w9WgXcQ").draft
        url, prompt = video.calls[0]
        self.assertEqual(url, "https://www.youtube.com/watch?v=dQw4w9WgXcQ")
        self.assertIn("cooking video", prompt)
        self.assertNotIn("The recipe:", prompt)
        self.assertEqual(draft["name"], "Hainanese Chicken Rice")
        self.assertEqual(draft["notes"], f"Source: {url}")
        self.assertEqual(draft["ingredients"][1]["amount"], "")
        self.assertIn("video", draft["checks"][0])
        with self.assertRaisesRegex(ValueError, "YouTube"):
            importer.read_video("https://example.com")
        with self.assertRaisesRegex(ValueError, "Gemini key"):
            RecipeImporter().read_video("https://youtu.be/dQw4w9WgXcQ")

    def test_the_backup_key_is_tried_when_busy(self):
        from unittest import mock
        from AI.ai_provider_error import AIProviderError
        from AI.gemini_video_reader import GeminiVideoReader

        class Busy(Exception):
            code = 429

        used = []

        def client(api_key, http_options=None):
            used.append(api_key)
            models = mock.Mock()
            if api_key == "first":
                models.generate_content.side_effect = Busy("rate limit")
            else:
                models.generate_content.return_value = mock.Mock(text='{"name": "x"}')
            return mock.Mock(models=models)

        with mock.patch("AI.gemini_video_reader.genai.Client", side_effect=client):
            reader = GeminiVideoReader(["first", "second"], model_name="m")
            self.assertEqual(reader.read("https://www.youtube.com/watch?v=x", "p"), '{"name": "x"}')
            self.assertEqual(used, ["first", "second"])
            with self.assertRaisesRegex(AIProviderError, "rate limit"):
                GeminiVideoReader(["first"], model_name="m").read("u", "p")
        with self.assertRaises(RuntimeError):
            GeminiVideoReader([None, ""])

    def test_the_desktop_link_tab(self):
        os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
        from PySide6.QtWidgets import QApplication
        from GUI.dialogs.import_recipe_dialog import ImportRecipeDialog
        QApplication.instance() or QApplication([])
        dialog = ImportRecipeDialog(RecipeImporter(video=FakeVideo("{}")))
        dialog.url_input.setText("https://youtu.be/dQw4w9WgXcQ")
        self.assertEqual(dialog.read_button.text(), "Watch the video with AI · 1 AI call")
        self.assertTrue(dialog.read_button.isEnabled())
        dialog.url_input.setText("https://example.com/recipe")
        self.assertEqual(dialog.read_button.text(), "Read recipe · no AI")
        without = ImportRecipeDialog(RecipeImporter())
        without.url_input.setText("https://youtu.be/dQw4w9WgXcQ")
        self.assertFalse(without.read_button.isEnabled())
        self.assertIn("Gemini key", without.link_hint.text())


class PhoneAndDesktopTests(unittest.TestCase):
    def test_the_phone_routes(self):
        from tests.test_server import ServerTestCase
        case = ServerTestCase()
        case.setUp()
        try:
            client = case.client
            found = client.post("/api/recipes/import", json={"text": TEXT}).json()
            self.assertTrue(found["found"])
            editor = found["editor"]
            self.assertEqual(editor["mode"], "import")
            self.assertEqual(editor["recipe"]["name"], "Easy Garlic Chicken")
            self.assertIn("appliance:stovetop", editor["equipment"]["ticked"])
            self.assertEqual(editor["recipe"]["ingredients"][0]["line"], "300g chicken thigh")
            missing = client.post("/api/recipes/import", json={"text": "hello"}).json()
            self.assertFalse(missing["found"])
            self.assertEqual(client.post("/api/recipes/import", json={}).status_code, 400)
            self.assertEqual(client.post("/api/recipes/import", json={
                "url": "https://youtu.be/x"}).status_code, 400)
            self.assertEqual(client.get("/api/recipe-import").json()["max_images"], 6)
            if not client.get("/api/recipe-import").json()["video"]:
                refused = client.post("/api/recipes/import", json={
                    "url": "https://youtu.be/dQw4w9WgXcQ", "video": True})
                self.assertEqual(refused.status_code, 400)
                self.assertIn("Gemini key", refused.json()["detail"])
            if not client.get("/api/recipe-import").json()["images"]:
                self.assertEqual(client.post("/api/recipes/import/images", content=picture(9, 9),
                                             headers={"Content-Type": "image/png"}).status_code, 400)
            self.assertEqual(client.post("/api/recipes/import/images", content=b"x",
                                         headers={"Content-Type": "text/plain"}).status_code, 400)
            # saving the checked draft makes it the user's own recipe
            rows = [dict(row, price=row["price"] or "1.00")
                    for row in editor["recipe"]["ingredients"]]
            saved = client.post("/api/recipes/own", json={
                **editor["recipe"], "ingredients": rows, "original": None,
                **editor["equipment"], "save_anyway": True}).json()
            self.assertTrue(saved["saved"])
            self.assertTrue(case.context.recipe_store.is_own("Easy Garlic Chicken"))
        finally:
            case.doCleanups()

    def test_the_desktop_editor_checks_an_import(self):
        os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
        from PySide6.QtWidgets import QApplication
        from GUI.components.recipe_editor import RecipeEditor
        QApplication.instance() or QApplication([])
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        store = RecipeStore(os.path.join(folder.name, "r"))
        draft = RecipeImporter(store).read(text=TEXT).draft
        editor = RecipeEditor(store)
        editor.edit_import(draft)
        self.assertTrue(editor.import_banner.isVisibleTo(editor))
        rows = editor._rows(editor._ingredients)
        self.assertIn("range", rows[1].hint.text())
        self.assertIsNone(editor._read())               # no prices yet: asks for them
        for row in rows:
            row.price.setText("1.50")
        saved = []
        editor.saved.connect(saved.append)
        editor._save()
        self.assertEqual(saved, ["Easy Garlic Chicken"])
        self.assertEqual(store.notes_for("Easy Garlic Chicken"), "")
        editor.edit(None)
        self.assertFalse(editor.import_banner.isVisibleTo(editor))


if __name__ == "__main__":
    unittest.main()
